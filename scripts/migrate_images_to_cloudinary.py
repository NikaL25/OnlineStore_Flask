"""
Safe, idempotent image migration script: Local media/ -> Cloudinary -> Neon PostgreSQL.
- Discovers all local images in media/ and all product_picture references in PostgreSQL.
- Uploads each unique image to Cloudinary via the official Cloudinary Python SDK.
- Preserves mapping of old paths to new Cloudinary secure_url values.
- Skips already-uploaded images on re-runs unless --force is passed.
- Verifies HTTP accessibility of each uploaded Cloudinary URL.
- Updates product.product_picture in PostgreSQL while keeping local media/ files intact.
- Generates a detailed JSON report at scripts/cloudinary_migration_report.json.
"""
import argparse
import json
import os
import sys
from pathlib import Path
import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.config import normalize_database_url  # noqa: E402
from src.utils.cloudinary_helper import (  # noqa: E402
    is_cloudinary_configured,
    upload_image_to_cloudinary,
)

load_dotenv(BASE_DIR / '.env.local')
load_dotenv(BASE_DIR / '.env', override=True)

MEDIA_DIR = BASE_DIR / 'media'
REPORT_PATH = BASE_DIR / 'scripts' / 'cloudinary_migration_report.json'


def extract_filename(db_path: str) -> str | None:
    if not db_path:
        return None
    val = db_path.strip()
    if val.startswith(('http://', 'https://')):
        return None
    for prefix in ('./media/', '/media/', 'media/'):
        if val.startswith(prefix):
            return val[len(prefix):]
    return Path(val).name


def load_existing_mapping() -> dict[str, str]:
    if not REPORT_PATH.exists():
        return {}
    try:
        data = json.loads(REPORT_PATH.read_text(encoding='utf-8'))
        return data.get('file_mapping', {})
    except Exception:
        return {}


def verify_url_accessible(url: str) -> bool:
    try:
        resp = requests.head(url, timeout=10, allow_redirects=True)
        if resp.status_code == 200:
            return True
        resp_get = requests.get(url, timeout=10, stream=True)
        return resp_get.status_code == 200
    except Exception:
        return False


def migrate_images(dry_run: bool = False, force: bool = False):
    raw_pg_url = os.environ.get('DATABASE_URL_UNPOOLED') or os.environ.get('DATABASE_URL')
    pg_url = normalize_database_url(raw_pg_url)
    if not pg_url:
        raise RuntimeError('DATABASE_URL is not configured.')

    engine = create_engine(pg_url, pool_pre_ping=True)

    # 1. Discover local files in media/
    local_files = sorted([p for p in MEDIA_DIR.iterdir() if p.is_file()]) if MEDIA_DIR.exists() else []
    print(f'[1/4] Found {len(local_files)} image files in {MEDIA_DIR}:')
    for f in local_files:
        print(f'      - {f.name} ({f.stat().st_size} bytes)')

    # 2. Inspect product rows in PostgreSQL
    with engine.connect() as conn:
        products = conn.execute(
            text('SELECT id, product_name, product_picture FROM product ORDER BY id ASC')
        ).mappings().all()

    print(f'[2/4] Found {len(products)} products in PostgreSQL.')

    existing_mapping = {} if force else load_existing_mapping()
    cloudinary_ready = is_cloudinary_configured()

    report = {
        'cloudinary_configured': cloudinary_ready,
        'dry_run': dry_run,
        'total_local_files': len(local_files),
        'total_products': len(products),
        'file_mapping': dict(existing_mapping),
        'successful_uploads': [],
        'skipped_already_migrated': [],
        'failed_uploads': [],
        'product_updates': [],
    }

    if not cloudinary_ready and not dry_run:
        print(
            '\n[!] CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET are not set in .env yet.\n'
            '    Running in inventory & verification mode (no remote upload performed).\n'
            '    Once you add your Cloudinary credentials to .env, re-run:\n'
            '      python scripts/migrate_images_to_cloudinary.py'
        )
        dry_run = True
        report['dry_run'] = True

    # 3. Upload local files to Cloudinary
    print('[3/4] Processing image uploads to Cloudinary...')
    for file_path in local_files:
        fname = file_path.name
        if fname in report['file_mapping'] and not force:
            cached_url = report['file_mapping'][fname]
            print(f'      [SKIP] {fname} already mapped -> {cached_url}')
            report['skipped_already_migrated'].append({'file': fname, 'secure_url': cached_url})
            continue

        if dry_run:
            print(f'      [DRY-RUN] Ready to upload: {fname}')
            continue

        try:
            public_id = Path(secure_filename(fname)).stem
            res = upload_image_to_cloudinary(
                str(file_path),
                folder='flask_shopper/products',
                public_id=public_id,
            )
            secure_url = res['secure_url']
            accessible = verify_url_accessible(secure_url)
            if not accessible:
                raise RuntimeError(f'Uploaded URL {secure_url} failed HTTP accessibility check.')

            report['file_mapping'][fname] = secure_url
            report['successful_uploads'].append(
                {
                    'file': fname,
                    'public_id': res.get('public_id'),
                    'secure_url': secure_url,
                    'bytes': res.get('bytes'),
                    'format': res.get('format'),
                }
            )
            print(f'      [OK] Uploaded {fname} -> {secure_url}')
        except Exception as exc:
            print(f'      [ERROR] Failed to upload {fname}: {exc}')
            report['failed_uploads'].append({'file': fname, 'error': str(exc)})

    # 4. Update product_picture links in PostgreSQL
    print('[4/4] Updating product image URLs in PostgreSQL...')
    with engine.begin() as conn:
        for prod in products:
            pid = prod['id']
            pname = prod['product_name']
            old_pic = prod['product_picture']

            if old_pic.startswith('https://res.cloudinary.com/'):
                report['skipped_already_migrated'].append(
                    {'product_id': pid, 'product_name': pname, 'url': old_pic}
                )
                continue

            fname = extract_filename(old_pic)
            new_url = report['file_mapping'].get(fname) if fname else None

            if new_url and not dry_run:
                conn.execute(
                    text('UPDATE product SET product_picture = :new_url WHERE id = :id'),
                    {'new_url': new_url, 'id': pid},
                )
                report['product_updates'].append(
                    {
                        'product_id': pid,
                        'product_name': pname,
                        'old_picture': old_pic,
                        'new_picture': new_url,
                        'status': 'updated_to_cloudinary',
                    }
                )
                print(f'      [UPDATED] Product #{pid} ({pname}) -> {new_url}')
            else:
                # Normalize legacy './media/...' to '/media/...' so nested routes always resolve cleanly
                normalized_local = f'/media/{fname}' if fname else old_pic
                if old_pic != normalized_local:
                    conn.execute(
                        text('UPDATE product SET product_picture = :norm WHERE id = :id'),
                        {'norm': normalized_local, 'id': pid},
                    )
                report['product_updates'].append(
                    {
                        'product_id': pid,
                        'product_name': pname,
                        'old_picture': old_pic,
                        'current_picture': normalized_local,
                        'local_file_exists': (MEDIA_DIR / fname).exists() if fname else False,
                        'status': 'pending_cloudinary_credentials' if dry_run else 'unmapped',
                    }
                )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'\nImage migration script completed. Report saved to {REPORT_PATH}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Migrate local product images to Cloudinary.')
    parser.add_argument('--dry-run', action='store_true', help='Verify files without uploading to Cloudinary.')
    parser.add_argument('--force', action='store_true', help='Re-upload even if already mapped in report.')
    args = parser.parse_args()
    migrate_images(dry_run=args.dry_run, force=args.force)
