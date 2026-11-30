import os
from pathlib import Path
import cloudinary
import cloudinary.uploader
from flask import current_app
from werkzeug.utils import secure_filename


def _get_cloudinary_creds() -> tuple[str, str, str]:
    try:
        cfg = current_app.config
        cloud_name = cfg.get('CLOUDINARY_CLOUD_NAME') or os.environ.get('CLOUDINARY_CLOUD_NAME', '')
        api_key = cfg.get('CLOUDINARY_API_KEY') or os.environ.get('CLOUDINARY_API_KEY', '')
        api_secret = cfg.get('CLOUDINARY_API_SECRET') or os.environ.get('CLOUDINARY_API_SECRET', '')
    except RuntimeError:
        cloud_name = os.environ.get('CLOUDINARY_CLOUD_NAME', '')
        api_key = os.environ.get('CLOUDINARY_API_KEY', '')
        api_secret = os.environ.get('CLOUDINARY_API_SECRET', '')

    return cloud_name.strip(), api_key.strip(), api_secret.strip()


def is_cloudinary_configured() -> bool:
    cloud_name, api_key, api_secret = _get_cloudinary_creds()
    placeholders = {'', 'your_cloud_name', 'your_api_key', 'your_api_secret'}
    return (
        cloud_name not in placeholders
        and api_key not in placeholders
        and api_secret not in placeholders
    )


def configure_cloudinary() -> bool:
    if not is_cloudinary_configured():
        return False
    cloud_name, api_key, api_secret = _get_cloudinary_creds()
    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )
    return True


def upload_image_to_cloudinary(
    file_or_path,
    folder: str = 'flask_shopper/products',
    public_id: str | None = None,
) -> dict:
    """
    Upload a file stream or local file path to Cloudinary using the official SDK.
    Returns the Cloudinary upload response dictionary (containing 'secure_url', 'public_id', etc.).
    """
    if not configure_cloudinary():
        raise RuntimeError(
            'Cloudinary credentials (CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET) are not configured.'
        )

    upload_kwargs = {
        'folder': folder,
        'resource_type': 'image',
        'overwrite': True,
        'unique_filename': public_id is None,
        'use_filename': True,
    }
    if public_id:
        upload_kwargs['public_id'] = public_id

    result = cloudinary.uploader.upload(file_or_path, **upload_kwargs)
    if not result or 'secure_url' not in result:
        raise RuntimeError(f'Cloudinary upload did not return a secure_url: {result}')
    return result


def save_product_image(file_storage) -> str:
    """
    Uploads a Werkzeug FileStorage image directly to Cloudinary without writing to local disk.
    In local development without Cloudinary credentials configured, falls back to local /media/.
    In production, requires Cloudinary so no images are stored on ephemeral Render disk.
    """
    if is_cloudinary_configured():
        stem = Path(secure_filename(file_storage.filename)).stem
        result = upload_image_to_cloudinary(file_storage, folder='flask_shopper/products', public_id=stem or None)
        return result['secure_url']

    is_prod = False
    try:
        is_prod = current_app.config.get('FLASK_ENV') == 'production' or not current_app.config.get('DEBUG', True)
    except RuntimeError:
        is_prod = os.environ.get('FLASK_ENV', '').lower() == 'production'

    if is_prod:
        raise RuntimeError(
            'Cloudinary is required in Production mode. Please set CLOUDINARY_CLOUD_NAME, '
            'CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET.'
        )

    file_name = secure_filename(file_storage.filename)
    try:
        media_dir = current_app.config.get('MEDIA_FOLDER', './media')
    except RuntimeError:
        media_dir = './media'
    os.makedirs(media_dir, exist_ok=True)
    disk_path = os.path.join(media_dir, file_name)
    file_storage.save(disk_path)
    return f'/media/{file_name}'


def resolve_image_url(raw_path: str | None) -> str:
    """
    Normalize product image URLs for templates:
    - Cloudinary / external HTTPS URLs are returned as-is.
    - Legacy relative paths like './media/foo.png' are normalized to '/media/foo.png'.
    """
    if not raw_path:
        return ''
    path = raw_path.strip()
    if path.startswith(('http://', 'https://')):
        return path
    if path.startswith('./media/'):
        return '/' + path[2:]
    if path.startswith('media/'):
        return '/' + path
    return path
