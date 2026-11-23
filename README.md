# JobX

A Flask booking marketplace for construction and repair professionals.

## Deploy to Render

1. Push this repository to GitHub and select **New → Blueprint** in Render.
   Connect the repository and apply the settings in `render.yaml`.
2. The Blueprint creates a Python web service, PostgreSQL database, and a
   persistent disk for worker photos and portfolio media. These resources use
   paid Render plans; the disk is necessary because Render's service
   filesystem is otherwise temporary.
3. After the first deploy, open the web service's **Environment** page and
   retrieve the generated `ADMIN_PASSWORD`, or replace it with a strong
   password. Set a custom value before the first deploy if preferred. The
   generated `SECRET_KEY` and database connection are configured by the
   Blueprint.
4. Visit the service's `onrender.com` URL and sign in at `/admin/login`.
   Change the admin password after signing in if you used a generated value.

The app creates its database tables on startup. It creates the initial admin
account using `ADMIN_PASSWORD`; changing that environment variable later does
not reset an existing admin password. Keep the Render database and disk
attached when redeploying so records and uploads remain available.

Uploads accept images and videos and are limited to 90 MB per request. When
Cloudinary is configured, worker and portfolio photos upload directly from the
admin's browser to Cloudinary, so image bytes and image transformations do not
consume Render request time or CPU. Cloudinary serves responsive AVIF/WebP
variants where supported, with automatic quality and width-based variants.
Video uploads continue to use the existing upload flow and are not played or
downloaded on the homepage; they load only when opened.

### Configure external image storage

1. Create a Cloudinary account and copy its `CLOUDINARY_URL` from the
   Cloudinary dashboard.
2. In Render, add `CLOUDINARY_URL` as a private environment variable. Do not
   commit it or put it in browser-side code. Alternatively, set
   `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET`.
3. Deploy. The admin image uploader will then use signed, direct-to-Cloudinary
   uploads. Existing local files continue to work until migrated.
4. Back up the database and existing upload directory. With the application
   environment and existing uploads available, run
   `python scripts/migrate_images_to_cloudinary.py`. The command migrates
   worker and portfolio photos incrementally, stores the Cloudinary references
   in the existing records, and deliberately leaves every local original in
   place.
5. Verify the migrated profiles and images on desktop and mobile before
   considering any separate archival or removal of the originals.

The migration command is safe to rerun: already-migrated records are skipped
and deterministic Cloudinary IDs are used for each record. It migrates worker
photos, portfolio photos, and existing video poster images, but does not
migrate portfolio video files.

## Run locally

Install dependencies with `pip install -r requirements.txt`, then run
`python app.py`. Without database environment variables, the app uses local
SQLite (`jobs.db`) and stores uploads in `static/uploads`.

For local PostgreSQL, set `DATABASE_URL`, `SECRET_KEY`, and `ADMIN_PASSWORD`
in your shell before starting the app. In production, the app requires those
secrets and a database URL rather than falling back to development defaults.
