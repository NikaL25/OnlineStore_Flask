import os
import uuid
from flask import Blueprint, render_template, flash, redirect, request, jsonify, current_app
from flask_login import login_required, current_user
from intasend import APIService

from src.models.models import Product, Cart, Order
from src import db
from src.views.test import phone_number

views = Blueprint('views', __name__)


def _calculate_cart_totals(customer_id: int):
    cart_items = Cart.query.filter_by(customer_link=customer_id).all()
    amount = sum(item.product.current_price * item.quantity for item in cart_items if item.product)
    shipping = 200 if cart_items else 0
    return cart_items, amount, amount + shipping


@views.route('/')
def home():
    items = Product.query.filter_by(flash_sale=True).all()
    all_items = Product.query.order_by(Product.date_added.desc()).all()
    user_cart = (
        Cart.query.filter_by(customer_link=current_user.id).all()
        if current_user.is_authenticated
        else []
    )
    return render_template('home.html', items=items, all_items=all_items, cart=user_cart)


@views.route('/product/<int:item_id>')
def product_detail(item_id):
    product = db.session.get(Product, item_id)
    if not product:
        return render_template('404.html'), 404
    related_items = (
        Product.query.filter(Product.id != item_id)
        .order_by(Product.date_added.desc())
        .limit(4)
        .all()
    )
    return render_template('product_detail.html', item=product, related_items=related_items)


@views.route('/add-to-cart/<int:item_id>')
@login_required
def add_to_cart(item_id):
    item_to_add = db.session.get(Product, item_id)
    if not item_to_add:
        flash('Product not found')
        return redirect(request.referrer or '/')

    item_exists = Cart.query.filter_by(product_link=item_id, customer_link=current_user.id).first()
    if item_exists:
        try:
            item_exists.quantity = item_exists.quantity + 1
            db.session.commit()
            flash(f'Quantity of {item_exists.product.product_name} has been updated')
            return redirect(request.referrer or '/')
        except Exception as e:
            db.session.rollback()
            print('Quantity not Updated', e)
            flash(f'Quantity of {item_exists.product.product_name} not updated')
            return redirect(request.referrer or '/')

    new_cart_item = Cart()
    new_cart_item.quantity = 1
    new_cart_item.product_link = item_to_add.id
    new_cart_item.customer_link = current_user.id

    try:
        db.session.add(new_cart_item)
        db.session.commit()
        flash(f'{item_to_add.product_name} added to cart')
    except Exception as e:
        db.session.rollback()
        print('Item not added to cart', e)
        flash(f'{item_to_add.product_name} has not been added to cart')

    return redirect(request.referrer or '/')


@views.route('/cart')
@login_required
def show_cart():
    cart, amount, total = _calculate_cart_totals(current_user.id)
    return render_template('cart.html', cart=cart, amount=amount, total=total)


@views.route('/pluscart')
@login_required
def plus_cart():
    cart_id = request.args.get('cart_id', type=int)
    cart_item = db.session.get(Cart, cart_id) if cart_id else None
    if not cart_item or cart_item.customer_link != current_user.id:
        return jsonify({'error': 'Cart item not found'}), 404

    cart_item.quantity = cart_item.quantity + 1
    db.session.commit()

    _, amount, total = _calculate_cart_totals(current_user.id)

    data = {
        'quantity': cart_item.quantity,
        'amount': amount,
        'total': total,
    }
    return jsonify(data)


@views.route('/minuscart')
@login_required
def minus_cart():
    cart_id = request.args.get('cart_id', type=int)
    cart_item = db.session.get(Cart, cart_id) if cart_id else None
    if not cart_item or cart_item.customer_link != current_user.id:
        return jsonify({'error': 'Cart item not found'}), 404

    if cart_item.quantity > 1:
        cart_item.quantity = cart_item.quantity - 1
        db.session.commit()

    _, amount, total = _calculate_cart_totals(current_user.id)

    data = {
        'quantity': cart_item.quantity,
        'amount': amount,
        'total': total,
    }
    return jsonify(data)


@views.route('/removecart')
@login_required
def remove_cart():
    cart_id = request.args.get('cart_id', type=int)
    cart_item = db.session.get(Cart, cart_id) if cart_id else None
    if not cart_item or cart_item.customer_link != current_user.id:
        return jsonify({'error': 'Cart item not found'}), 404

    removed_qty = cart_item.quantity
    db.session.delete(cart_item)
    db.session.commit()

    _, amount, total = _calculate_cart_totals(current_user.id)

    data = {
        'quantity': removed_qty,
        'amount': amount,
        'total': total,
    }
    return jsonify(data)


@views.route('/place-order')
@login_required
def place_order():
    customer_cart = Cart.query.filter_by(customer_link=current_user.id).all()
    if customer_cart:
        try:
            total = 0
            for item in customer_cart:
                total += item.product.current_price * item.quantity

            api_token = current_app.config.get('INTASEND_API_TOKEN') or os.environ.get('INTASEND_API_TOKEN', '')
            api_pub_key = current_app.config.get('INTASEND_PUBLISHABLE_KEY') or os.environ.get('INTASEND_PUBLISHABLE_KEY', '')
            test_mode = current_app.config.get('INTASEND_TEST_MODE', True)

            order_status = 'Pending'
            payment_id = str(uuid.uuid4())

            if api_token and api_pub_key:
                try:
                    service = APIService(token=api_token, publishable_key=api_pub_key, test=test_mode)
                    create_order_response = service.collect.mpesa_stk_push(
                        phone_number=phone_number,
                        email=current_user.email,
                        amount=total + 200,
                        narrative='Purchase of goods',
                    )
                    order_status = create_order_response['invoice']['state'].capitalize()
                    payment_id = create_order_response['id']
                except Exception as payment_err:
                    print('IntaSend gateway warning (using fallback order creation):', payment_err)

            for item in customer_cart:
                new_order = Order()
                new_order.quantity = item.quantity
                new_order.price = item.product.current_price
                new_order.status = order_status
                new_order.payment_id = payment_id

                new_order.product_link = item.product_link
                new_order.customer_link = item.customer_link

                db.session.add(new_order)

                product = db.session.get(Product, item.product_link)
                if product:
                    product.in_stock -= item.quantity

                db.session.delete(item)

            db.session.commit()
            flash('Order Placed Successfully')
            return redirect('/orders')
        except Exception as e:
            db.session.rollback()
            print(e)
            flash('Order not placed')
            return redirect('/')
    else:
        flash('Your cart is Empty')
        return redirect('/')


@views.route('/orders')
@login_required
def order():
    orders = Order.query.filter_by(customer_link=current_user.id).order_by(Order.id.desc()).all()
    return render_template('orders.html', orders=orders)


@views.route('/search', methods=['GET', 'POST'])
def search():
    search_query = ''
    if request.method == 'POST':
        search_query = (request.form.get('search') or '').strip()
    else:
        search_query = (request.args.get('search') or request.args.get('q') or '').strip()

    if search_query:
        items = Product.query.filter(Product.product_name.ilike(f'%{search_query}%')).all()
        return render_template(
            'search.html',
            items=items,
            search_query=search_query,
            cart=Cart.query.filter_by(customer_link=current_user.id).all()
            if current_user.is_authenticated
            else [],
        )

    return render_template('search.html', items=[], search_query='')
