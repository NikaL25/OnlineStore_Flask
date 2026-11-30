"""
Comprehensive end-to-end verification suite for FlaskShopper (Stage 8).
Tests:
1. Neon PostgreSQL connectivity, health check, and migrated data integrity.
2. Public storefront routes (/, /product/<id>, /search GET & POST, /media/<file>, 404).
3. User registration, login, profile, IDOR protection, password change, logout.
4. Cart workflow (/add-to-cart, /cart DOM structure for myScript.js, /pluscart, /minuscart, /removecart, /place-order, /orders).
5. Admin panel & Cloudinary SDK upload integration (/shop-items, /add-shop-items, /update-item, /delete-item, /view-orders, /update-order).
6. Production configuration, WSGI entrypoints, Gunicorn config, and Render Blueprint structure.
Cleans up all temporary test records and resets PostgreSQL sequences to exact post-migration values.
"""
import io
import os
import sys
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import app  # noqa: E402
from wsgi import app as wsgi_app  # noqa: E402
from src import db, create_app  # noqa: E402
from src.models.models import Customer, Product, Cart, Order  # noqa: E402


def run_all_tests():
    print('=== [STAGE 8] COMPREHENSIVE PRODUCTION VERIFICATION ===\n')

    # 1. WSGI & Database Connectivity
    assert app is wsgi_app, 'wsgi.py must expose the main Flask app instance'
    db_uri = app.config['SQLALCHEMY_DATABASE_URI']
    assert 'neon.tech' in db_uri or db_uri.startswith('postgresql'), f'Expected Neon PostgreSQL URI, got: {db_uri}'
    print('[PASS] 1. Flask app & WSGI connected to Neon PostgreSQL.')

    app.config['WTF_CSRF_ENABLED'] = False

    with app.app_context():
        # Clean up any leftover QA user from an interrupted previous run
        stale = Customer.query.filter_by(email='qa_production_test@example.com').first()
        if stale:
            Order.query.filter_by(customer_link=stale.id).delete()
            Cart.query.filter_by(customer_link=stale.id).delete()
            db.session.delete(stale)
            db.session.commit()
            db.session.execute(
                text("""
                    SELECT setval(
                        pg_get_serial_sequence('"customer"', 'id'),
                        COALESCE((SELECT MAX(id) FROM "customer"), 1),
                        (SELECT COUNT(*) > 0 FROM "customer")
                    )
                """)
            )
            db.session.commit()

        # Verify initial counts in Neon
        assert Customer.query.count() == 3
        assert Product.query.count() == 5
        assert Order.query.count() == 8
        print('[PASS] 2. Neon PostgreSQL row counts verified (3 customers, 5 products, 8 orders).')

    with app.test_client() as client:
        # 2. Health check & Public routes
        r = client.get('/health')
        assert r.status_code == 200 and r.get_json()['status'] == 'ok'

        r = client.get('/')
        assert r.status_code == 200
        html_home = r.get_data(as_text=True)
        assert 'Samsung Galaxy S23 Ultra' in html_home
        assert 'Huawei P30' in html_home

        for pid in range(1, 6):
            rp = client.get(f'/product/{pid}')
            assert rp.status_code == 200, f'/product/{pid} failed with {rp.status_code}'

        rs_post = client.post('/search', data={'search': 'Iphone'})
        assert rs_post.status_code == 200 and 'Iphone 16' in rs_post.get_data(as_text=True)

        rs_get = client.get('/search?q=Samsung')
        assert rs_get.status_code == 200 and 'Samsung Galaxy S23 Ultra' in rs_get.get_data(as_text=True)

        r404 = client.get('/nonexistent-page-test')
        assert r404.status_code == 404
        print('[PASS] 3. Public routes (/health, /, /product/<id>, /search, 404) verified.')

        # 3. Registration, Login, Profile, IDOR, Password Change
        test_email = 'qa_production_test@example.com'
        r_signup = client.post(
            '/sign-up',
            data={
                'email': test_email,
                'username': 'qa_tester',
                'password1': 'TestPass123!',
                'password2': 'TestPass123!',
            },
            follow_redirects=True,
        )
        assert r_signup.status_code == 200

        with app.app_context():
            test_user = Customer.query.filter_by(email=test_email).first()
            assert test_user is not None, 'Test user was not created in Neon PostgreSQL'
            test_user_id = test_user.id
            assert test_user_id == 4, f'Expected auto-incremented customer ID 4, got {test_user_id}'

        r_login = client.post(
            '/login',
            data={'email': test_email, 'password': 'TestPass123!'},
            follow_redirects=True,
        )
        assert r_login.status_code == 200

        # Own profile works
        r_prof = client.get(f'/profile/{test_user_id}')
        assert r_prof.status_code == 200 and 'qa_tester' in r_prof.get_data(as_text=True)

        # IDOR protection: cannot view user #2's profile or admin panel
        assert client.get('/profile/2').status_code == 404
        assert client.get('/shop-items').status_code == 404

        # Password change redirect check
        r_pw = client.post(
            f'/change-password/{test_user_id}',
            data={
                'current_password': 'TestPass123!',
                'new_password': 'NewTestPass456!',
                'confirm_new_password': 'NewTestPass456!',
            },
            follow_redirects=False,
        )
        assert r_pw.status_code in (301, 302) and r_pw.headers['Location'].endswith(f'/profile/{test_user_id}')
        print('[PASS] 4. Auth workflow (Sign-Up, Login, Profile, IDOR protection, Password Change) verified.')

        # 4. Cart, AJAX endpoints, DOM compatibility with myScript.js, and Order placement
        r_add = client.get('/add-to-cart/1', follow_redirects=True)
        assert r_add.status_code == 200

        with app.app_context():
            cart_item = Cart.query.filter_by(customer_link=test_user_id, product_link=1).first()
            assert cart_item is not None
            cid = cart_item.id

        r_cart = client.get('/cart')
        assert r_cart.status_code == 200
        cart_html = r_cart.get_data(as_text=True)
        # Ensure all DOM identifiers required by myScript.js exist
        for marker in ('plus-cart', 'minus-cart', 'remove-cart', f'quantity{cid}', 'amount_tt', 'totalamount'):
            assert marker in cart_html, f'Missing DOM identifier in cart.html: {marker}'

        r_plus = client.get(f'/pluscart?cart_id={cid}')
        assert r_plus.status_code == 200 and r_plus.get_json()['quantity'] == 2

        r_minus = client.get(f'/minuscart?cart_id={cid}')
        assert r_minus.status_code == 200 and r_minus.get_json()['quantity'] == 1

        # Lower bound test: minus at quantity 1 stays 1
        r_minus_bound = client.get(f'/minuscart?cart_id={cid}')
        assert r_minus_bound.status_code == 200 and r_minus_bound.get_json()['quantity'] == 1

        # Place order
        r_order = client.get('/place-order', follow_redirects=True)
        assert r_order.status_code == 200 and 'My Orders' in r_order.get_data(as_text=True)

        with app.app_context():
            created_order = Order.query.filter_by(customer_link=test_user_id).first()
            assert created_order is not None, 'Order was not created'
            created_order_id = created_order.id
            assert Cart.query.filter_by(customer_link=test_user_id).count() == 0
        print('[PASS] 5. Cart AJAX endpoints, DOM compatibility, and Order placement verified.')

        client.get('/logout')

        # 5. Admin Panel & Cloudinary Image Upload Test
        # Log in directly as Admin (Customer id=1) via test session
        with client.session_transaction() as sess:
            sess['_user_id'] = '1'
            sess['_fresh'] = True

        assert client.get('/shop-items').status_code == 200
        assert client.get('/view-orders').status_code == 200
        assert client.get(f'/update-order/{created_order_id}').status_code == 200

        # Test updating order status
        r_upd_ord = client.post(
            f'/update-order/{created_order_id}',
            data={'order_status': 'Out for delivery'},
            follow_redirects=True,
        )
        assert r_upd_ord.status_code == 200 and 'Out for delivery' in r_upd_ord.get_data(as_text=True)

        # Test adding and updating a product with Cloudinary SDK upload
        fake_cloudinary_url = 'https://res.cloudinary.com/demo/image/upload/v1/flask_shopper/products/test_device.png'
        with patch('src.utils.cloudinary_helper.is_cloudinary_configured', return_value=True), \
             patch('src.utils.cloudinary_helper.configure_cloudinary', return_value=True), \
             patch('cloudinary.uploader.upload', return_value={'secure_url': fake_cloudinary_url, 'public_id': 'test_device'}):

            r_add_prod = client.post(
                '/add-shop-items',
                data={
                    'product_name': 'QA Test Flagship Phone',
                    'current_price': 2999.0,
                    'previous_price': 3499.0,
                    'in_stock': 5,
                    'flash_sale': True,
                    'product_picture': (io.BytesIO(b'\x89PNG\r\n\x1a\nfakeimage'), 'test_device.png'),
                },
                content_type='multipart/form-data',
                follow_redirects=True,
            )
            assert r_add_prod.status_code == 200

        with app.app_context():
            qa_prod = Product.query.filter_by(product_name='QA Test Flagship Phone').first()
            assert qa_prod is not None
            assert qa_prod.product_picture == fake_cloudinary_url
            qa_prod_id = qa_prod.id

        # Test updating product WITHOUT re-uploading image (preserves existing Cloudinary URL)
        r_upd_prod = client.post(
            f'/update-item/{qa_prod_id}',
            data={
                'product_name': 'QA Test Flagship Phone Pro',
                'current_price': 2799.0,
                'previous_price': 3499.0,
                'in_stock': 8,
                'flash_sale': True,
            },
            content_type='multipart/form-data',
            follow_redirects=True,
        )
        assert r_upd_prod.status_code == 200

        with app.app_context():
            qa_prod_refreshed = db.session.get(Product, qa_prod_id)
            assert qa_prod_refreshed.product_name == 'QA Test Flagship Phone Pro'
            assert qa_prod_refreshed.product_picture == fake_cloudinary_url

        # Delete QA product via admin endpoint
        r_del_prod = client.get(f'/delete-item/{qa_prod_id}', follow_redirects=True)
        assert r_del_prod.status_code == 200
        print('[PASS] 6. Admin CRUD & Cloudinary direct upload verified.')

    # 6. Cleanup temporary test records & restore exact post-migration state in Neon PostgreSQL
    with app.app_context():
        Order.query.filter_by(id=created_order_id).delete()
        Cart.query.filter_by(customer_link=test_user_id).delete()
        Customer.query.filter_by(id=test_user_id).delete()
        prod1 = db.session.get(Product, 1)
        if prod1:
            prod1.in_stock = 16
        db.session.commit()

        # Re-synchronize sequences to exact migrated state
        for table in ('customer', 'product', 'cart', 'order'):
            q = f'"{table}"'
            db.session.execute(
                text(f"""
                    SELECT setval(
                        pg_get_serial_sequence('{q}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {q}), 1),
                        (SELECT COUNT(*) > 0 FROM {q})
                    )
                """)
            )
        db.session.commit()

        assert Customer.query.count() == 3
        assert Product.query.count() == 5
        assert Cart.query.count() == 0
        assert Order.query.count() == 8
    print('[PASS] 7. Neon PostgreSQL cleaned up and sequences restored to exact migrated state.')

    # 7. Verify Production Files
    for rel_path in ('render.yaml', 'requirements.txt', 'gunicorn.conf.py', 'wsgi.py', '.env.example', '.gitignore'):
        assert (BASE_DIR / rel_path).exists(), f'Missing required production file: {rel_path}'
    print('[PASS] 8. Production files (render.yaml, requirements.txt, gunicorn.conf.py, wsgi.py, .env.example) verified.')
    print('\n=== ALL STAGE 8 VERIFICATIONS PASSED SUCCESSFULLY ===')


if __name__ == '__main__':
    run_all_tests()
