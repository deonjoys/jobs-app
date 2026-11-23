"""Copy existing local worker and portfolio photos to Cloudinary without deleting originals."""

import hashlib
import json
import mimetypes
import os
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from app import (
    app,
    PORTFOLIO_DIR,
    WORKER_PHOTO_DIR,
    PortfolioImage,
    Worker,
    cloudinary_credentials,
    db,
)


def upload_image(path, folder, public_id):
    cloud_name, api_key, api_secret = cloudinary_credentials()
    if not all((cloud_name, api_key, api_secret)):
        raise RuntimeError('Configure CLOUDINARY_URL or CLOUDINARY_CLOUD_NAME/API_KEY/API_SECRET first.')

    timestamp = str(int(time.time()))
    params = {
        'folder': folder,
        'overwrite': 'true',
        'public_id': public_id,
        'timestamp': timestamp,
    }
    signature_base = '&'.join(f'{key}={params[key]}' for key in sorted(params))
    params['signature'] = hashlib.sha1(f'{signature_base}{api_secret}'.encode('utf-8')).hexdigest()
    params['api_key'] = api_key

    boundary = f'----jobs-app-{uuid.uuid4().hex}'
    mime_type = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    with open(path, 'rb') as image_file:
        image_bytes = image_file.read()
    parts = []
    for key, value in params.items():
        parts.append(
            (
                f'--{boundary}\r\n'
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f'{value}\r\n'
            ).encode('utf-8')
        )
    filename = os.path.basename(path).replace('"', '')
    parts.append(
        f'--{boundary}\r\n'
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f'Content-Type: {mime_type}\r\n\r\n'.encode('utf-8')
        + image_bytes
        + b'\r\n'
    )
    parts.append(f'--{boundary}--\r\n'.encode('utf-8'))
    body = b''.join(parts)
    request = Request(
        f'https://api.cloudinary.com/v1_1/{quote(cloud_name, safe="")}/image/upload',
        data=body,
        headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
    )
    try:
        with urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode('utf-8'))
    except HTTPError as error:
        details = error.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'Cloudinary upload failed for {path}: {details}') from error
    if not result.get('public_id') or not result.get('secure_url'):
        raise RuntimeError(f'Cloudinary returned incomplete image details for {path}.')
    return result


def migrate():
    migrated_workers = 0
    migrated_portfolio = 0
    with app.app_context():
        for worker in Worker.query.filter(
            Worker.photo_filename.isnot(None),
            Worker.photo_cloudinary_public_id.is_(None),
        ).order_by(Worker.id):
            path = os.path.join(WORKER_PHOTO_DIR, worker.photo_filename)
            public_id = f'job_s/artisans/{uuid.uuid5(uuid.NAMESPACE_URL, f"worker:{worker.id}").hex}'
            result = upload_image(path, 'job_s/artisans', public_id.rsplit('/', 1)[1])
            worker.photo_cloudinary_public_id = result['public_id']
            worker.photo_cloudinary_url = result['secure_url']
            db.session.commit()
            migrated_workers += 1
            print(f'Migrated worker photo {worker.id}: {result["public_id"]}')

        for image in PortfolioImage.query.order_by(PortfolioImage.id):
            if image.file_type == 'video':
                if image.thumbnail_filename and not image.thumbnail_cloudinary_public_id:
                    path = os.path.join(PORTFOLIO_DIR, image.thumbnail_filename)
                    public_id = f'job_s/portfolio/{uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio-thumbnail:{image.id}").hex}'
                    result = upload_image(path, 'job_s/portfolio', public_id.rsplit('/', 1)[1])
                    image.thumbnail_cloudinary_public_id = result['public_id']
                    image.thumbnail_cloudinary_url = result['secure_url']
                    db.session.commit()
                    migrated_portfolio += 1
                    print(f'Migrated video poster {image.id}: {result["public_id"]}')
                continue
            if image.cloudinary_public_id:
                continue
            path = os.path.join(PORTFOLIO_DIR, image.filename)
            public_id = f'job_s/portfolio/{uuid.uuid5(uuid.NAMESPACE_URL, f"portfolio:{image.id}").hex}'
            result = upload_image(path, 'job_s/portfolio', public_id.rsplit('/', 1)[1])
            image.cloudinary_public_id = result['public_id']
            image.cloudinary_url = result['secure_url']
            db.session.commit()
            migrated_portfolio += 1
            print(f'Migrated portfolio image {image.id}: {result["public_id"]}')

    print(f'Finished: {migrated_workers} worker photos and {migrated_portfolio} portfolio images/posters migrated.')
    print('Local originals were preserved.')


if __name__ == '__main__':
    migrate()
