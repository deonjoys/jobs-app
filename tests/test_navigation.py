import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, Booking, Worker, PortfolioImage, Trade
import app as app_module
import scripts.migrate_images_to_cloudinary as migration_module


def test_home_page_hides_admin_link_for_guests():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        response = client.get('/')
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'Admin Portal' not in html


def test_admin_login_reveals_admin_portal():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        response = client.post('/admin/login', follow_redirects=True)
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'JobX Admin' in html


def test_worker_profile_page_has_portfolio_lightbox_support():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                location='Accra',
                experience_years=5,
                bio='Experienced plumber.',
            )
            db.session.add(worker)
            db.session.flush()
            worker_id = worker.id
            db.session.add(PortfolioImage(worker_id=worker_id, filename='sample.jpg', caption='Kitchen install'))
            db.session.commit()

        response = client.get(f'/worker/{worker_id}')
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'portfolio-lightbox' in html
        assert 'View' in html


def test_video_portfolio_uses_play_preview_and_browser_mime_type():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.flush()
            db.session.add(
                PortfolioImage(
                    worker_id=worker.id,
                    filename='sample.mov',
                    thumbnail_filename='sample-thumbnail.jpg',
                )
            )
            worker_id = worker.id
            db.session.commit()

        response = client.get(f'/worker/{worker_id}')
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert 'class="video-preview"' in html
        assert 'src="/uploads/portfolio/sample-thumbnail.jpg"' in html
        assert 'data-media-mime="video/quicktime"' in html
        assert 'preload="auto"' in html

        home = client.get('/')
        home_html = home.get_data(as_text=True)
        assert 'src="/uploads/portfolio/sample-thumbnail.jpg"' in home_html
        initial_markup = re.sub(r'<script\b[^>]*>.*?</script>', '', home_html, flags=re.S)
        assert '<video' not in initial_markup

        portfolio = client.get(f'/api/worker/{worker_id}/portfolio')
        assert portfolio.json['images'][0]['mime_type'] == 'video/quicktime'
        assert portfolio.json['images'][0]['thumbnail_url'].endswith(
            '/uploads/portfolio/sample-thumbnail.jpg'
        )


def test_video_upload_saves_and_serves_generated_thumbnail(tmp_path, monkeypatch):
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    monkeypatch.setattr(app_module, 'PORTFOLIO_DIR', str(tmp_path))

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.commit()
            worker_id = worker.id

        with client.session_transaction() as session:
            session['is_admin'] = True
        response = client.post(
            f'/admin/workers/{worker_id}/upload',
            data={
                'files': [
                    (io.BytesIO(b'video data'), 'clip.mp4'),
                    (io.BytesIO(b'image data'), 'photo.png'),
                ],
                'thumbnail_0': (io.BytesIO(b'thumbnail data'), 'clip.jpg'),
            },
            content_type='multipart/form-data',
        )
        assert response.status_code == 200
        assert len(response.json['items']) == 2
        item = response.json['items'][0]
        assert item['thumbnail_url']
        thumbnail_response = client.get(item['thumbnail_url'])
        assert thumbnail_response.status_code == 200
        assert thumbnail_response.data == b'thumbnail data'
        assert response.json['items'][1]['thumbnail_url'] is None


def test_video_upload_accepts_m4v_and_thumbnail_endpoint(tmp_path, monkeypatch):
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    monkeypatch.setattr(app_module, 'PORTFOLIO_DIR', str(tmp_path))

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.commit()
            worker_id = worker.id

        with client.session_transaction() as session:
            session['is_admin'] = True
        response = client.post(
            f'/admin/workers/{worker_id}/upload',
            data={'files': (io.BytesIO(b'video data'), 'clip.m4v')},
            content_type='multipart/form-data',
        )
        assert response.status_code == 200
        item = response.json['items'][0]
        assert item['type'] == 'video'
        assert item['mime_type'] == 'video/mp4'

        thumbnail_response = client.post(
            f"/admin/portfolio/{item['id']}/thumbnail",
            data={'thumbnail': (io.BytesIO(b'poster'), 'clip.jpg')},
            content_type='multipart/form-data',
        )
        assert thumbnail_response.status_code == 200
        assert thumbnail_response.json['thumbnail_url']


def test_worker_edit_form_has_valid_form_structure_and_updates_captions():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.flush()
            image = PortfolioImage(worker_id=worker.id, filename='sample.jpg')
            db.session.add(image)
            db.session.commit()
            worker_id = worker.id
            image_id = image.id

        with client.session_transaction() as session:
            session['is_admin'] = True
        page = client.get(f'/admin/workers/{worker_id}/edit')
        html = page.get_data(as_text=True)
        depth = 0
        for tag in re.findall(r'</?form\b[^>]*>', html):
            if tag.startswith('</'):
                depth -= 1
            else:
                assert depth == 0, 'Worker edit page must not have nested forms'
                depth += 1
        assert depth == 0
        assert 'name="portfolio_images"' in html
        assert 'class="thumb-manager"' in html

        response = client.post(
            f'/admin/workers/{worker_id}/edit',
            data={
                'name': 'Jane Smith',
                'trade': 'Plumber',
                'phone': '+233200000000',
                'experience_years': '5',
                'status': 'Available',
                f'portfolio_caption_{image_id}': 'Bathroom renovation',
            },
        )
        assert response.status_code == 302
        with app.app_context():
            assert db.session.get(PortfolioImage, image_id).caption == 'Bathroom renovation'


def test_new_worker_upload_saves_video_thumbnail(tmp_path, monkeypatch):
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    monkeypatch.setattr(app_module, 'PORTFOLIO_DIR', str(tmp_path))

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        with client.session_transaction() as session:
            session['is_admin'] = True
        response = client.post(
            '/admin/workers/new',
            data={
                'name': 'Jane Smith',
                'trade': 'Plumber',
                'phone': '+233200000000',
                'experience_years': '5',
                'status': 'Available',
                'portfolio_images': (io.BytesIO(b'video data'), 'clip.mp4'),
                'portfolio_thumbnail_0': (io.BytesIO(b'thumbnail data'), 'clip.jpg'),
            },
            content_type='multipart/form-data',
        )
        assert response.status_code == 302
        with app.app_context():
            item = PortfolioImage.query.one()
            assert item.thumbnail_filename
            assert item.thumbnail_filename.endswith('.jpg')


def test_legacy_availability_labels_use_updated_names():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
                availability='["Small jobs", "Big contracts"]',
            )
            db.session.add(worker)
            db.session.commit()
            worker_id = worker.id

        profile = client.get(f'/worker/{worker_id}')
        assert 'Quick job' in profile.get_data(as_text=True)
        assert 'Full contract' in profile.get_data(as_text=True)

        with client.session_transaction() as session:
            session['is_admin'] = True
        form = client.get(f'/admin/workers/{worker_id}/edit')
        html = form.get_data(as_text=True)
        assert 'value="Quick job" checked' in html
        assert 'value="Full contract" checked' in html


def test_home_page_calls_workers_directly_without_booking_form():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            db.session.add(
                Worker(
                    name='John Doe',
                    trade='Mason',
                    phone='0200000000',
                    experience_years=3,
                )
            )
            db.session.commit()

        response = client.get('/')
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert 'href="tel:0200000000"' in html
        assert 'Send booking request' not in html
        assert 'bookingModal' not in html
        assert 'openBookingModal' not in html


def test_call_links_normalize_formatted_worker_phone_numbers():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233 (20) 000-0000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.commit()
            worker_id = worker.id

        home = client.get('/')
        assert 'href="tel:+233200000000"' in home.get_data(as_text=True)
        profile = client.get(f'/worker/{worker_id}')
        assert 'href="tel:+233200000000"' in profile.get_data(as_text=True)


def test_invalid_booking_does_not_create_record():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        response = client.post('/book', data={'worker_id': 'not-a-number'})
        assert response.status_code == 302
        with app.app_context():
            assert db.session.query(Booking).count() == 0


def test_invalid_worker_form_returns_validation_error_instead_of_500():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        with client.session_transaction() as session:
            session['is_admin'] = True
        response = client.post(
            '/admin/workers/new',
            data={
                'name': 'Invalid Worker',
                'trade': 'Plumber',
                'phone': '0200000000',
                'experience_years': 'not-a-number',
            },
        )
        assert response.status_code == 400


def test_admin_can_add_custom_trade_and_use_it_for_worker():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()

        with client.session_transaction() as session:
            session['is_admin'] = True

        response = client.post('/admin/trades/add', data={'name': 'Roofer'}, follow_redirects=True)
        assert response.status_code == 200
        assert b'Roofer was added' in response.data

        response = client.post(
            '/admin/workers/new',
            data={
                'name': 'Roof Expert',
                'trade': 'Roofer',
                'phone': '0200000001',
                'experience_years': '4',
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        with app.app_context():
            assert Trade.query.filter_by(name='Roofer').count() == 1
            assert Worker.query.filter_by(trade='Roofer').count() == 1


def test_cloudinary_worker_images_are_stored_and_delivered_responsively(monkeypatch):
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    monkeypatch.setenv('CLOUDINARY_CLOUD_NAME', 'test-cloud')
    monkeypatch.setenv('CLOUDINARY_API_KEY', 'test-key')
    monkeypatch.setenv('CLOUDINARY_API_SECRET', 'test-secret')
    artisan_id = 'job_s/artisans/' + ('a' * 32)
    portfolio_id = 'job_s/portfolio/' + ('b' * 32)

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
        with client.session_transaction() as session:
            session['is_admin'] = True

        signature = client.post('/admin/cloudinary-signature', json={'kind': 'artisan'})
        assert signature.status_code == 200
        assert signature.json['cloud_name'] == 'test-cloud'
        assert signature.json['folder'] == 'job_s/artisans'
        assert signature.json['api_key'] == 'test-key'
        assert len(signature.json['signature']) == 40
        assert 'test-secret' not in signature.get_data(as_text=True)

        response = client.post('/admin/workers/new', data={
            'name': 'Jane Smith',
            'trade': 'Plumber',
            'phone': '+233200000000',
            'experience_years': '5',
            'status': 'Available',
            'cloudinary_photo': json.dumps({
                'public_id': artisan_id,
                'secure_url': f'https://res.cloudinary.com/test-cloud/image/upload/v1/{artisan_id}.jpg',
            }),
            'cloudinary_portfolio_images': json.dumps([{
                'public_id': portfolio_id,
                'secure_url': f'https://res.cloudinary.com/test-cloud/image/upload/v1/{portfolio_id}.jpg',
            }]),
        })
        assert response.status_code == 302
        with app.app_context():
            worker = Worker.query.one()
            image = PortfolioImage.query.one()
            assert worker.photo_cloudinary_public_id == artisan_id
            assert image.cloudinary_public_id == portfolio_id
            assert '/f_auto,q_auto,w_800,c_limit/' in worker.photo_url
            assert '400w' in worker.photo_srcset
            assert '/f_auto,q_auto,w_1600,c_limit/' in image.url
            assert '320w' in image.srcset

        homepage = client.get('/')
        assert homepage.status_code == 200
        html = homepage.get_data(as_text=True)
        assert 'fetchpriority="high" loading="eager"' in html
        assert 'f_auto,q_auto,w_400,c_limit' in html


def test_video_poster_can_upload_directly_to_cloudinary(tmp_path, monkeypatch):
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    monkeypatch.setattr(app_module, 'PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.setenv('CLOUDINARY_CLOUD_NAME', 'test-cloud')
    monkeypatch.setenv('CLOUDINARY_API_KEY', 'test-key')
    monkeypatch.setenv('CLOUDINARY_API_SECRET', 'test-secret')
    poster_id = 'job_s/portfolio/' + ('c' * 32)

    with app.test_client() as client:
        with app.app_context():
            db.drop_all()
            db.create_all()
            worker = Worker(
                name='Jane Smith',
                trade='Plumber',
                phone='+233200000000',
                experience_years=5,
            )
            db.session.add(worker)
            db.session.commit()
            worker_id = worker.id
        with client.session_transaction() as session:
            session['is_admin'] = True

        response = client.post(
            f'/admin/workers/{worker_id}/upload',
            data={
                'files': (io.BytesIO(b'video data'), 'clip.mp4'),
                'cloudinary_video_thumbnails': json.dumps([{
                    'index': 0,
                    'public_id': poster_id,
                    'secure_url': f'https://res.cloudinary.com/test-cloud/image/upload/v1/{poster_id}.jpg',
                }]),
            },
            content_type='multipart/form-data',
        )
        assert response.status_code == 200
        assert response.json['items'][0]['thumbnail_url'].endswith(
            f'/f_auto,q_auto,w_320,c_limit/{poster_id}'
        )
        with app.app_context():
            image = PortfolioImage.query.one()
            assert image.thumbnail_cloudinary_public_id == poster_id


def test_existing_image_migration_sends_signed_multipart_without_deleting_source(tmp_path, monkeypatch):
    source = tmp_path / 'source.jpg'
    source.write_bytes(b'original image bytes')
    monkeypatch.setenv('CLOUDINARY_CLOUD_NAME', 'test-cloud')
    monkeypatch.setenv('CLOUDINARY_API_KEY', 'test-key')
    monkeypatch.setenv('CLOUDINARY_API_SECRET', 'test-secret')
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return json.dumps({
                'public_id': 'job_s/portfolio/deterministic-id',
                'secure_url': 'https://res.cloudinary.com/test-cloud/image/upload/v1/job_s/portfolio/deterministic-id.jpg',
            }).encode('utf-8')

    def fake_urlopen(request, timeout):
        captured['body'] = request.data
        captured['timeout'] = timeout
        return FakeResponse()

    monkeypatch.setattr(migration_module, 'urlopen', fake_urlopen)
    result = migration_module.upload_image(
        str(source),
        'job_s/portfolio',
        'deterministic-id',
    )
    assert result['public_id'].endswith('deterministic-id')
    assert b'name="signature"' in captured['body']
    assert b'original image bytes' in captured['body']
    assert captured['timeout'] == 120
    assert source.read_bytes() == b'original image bytes'
