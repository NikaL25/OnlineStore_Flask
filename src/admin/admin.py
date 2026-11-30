import os
from flask import Blueprint, render_template, flash, send_from_directory, redirect, request, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from src.forms.forms import ShopItemsForm, OrderForm
from src.models.models import Product, Order, Cart
from src.utils.cloudinary_helper import save_product_image
from src import db

admin = Blueprint('admin', __name__)


@admin.route('/media/<path:filename>')
def get_image(filename):
    media_folder = current_app.config.get('MEDIA_FOLDER', '../media')
    return send_from_directory(media_folder, filename)


@admin.route('/add-shop-items', methods=['GET', 'POST'])
@login_required
def add_shop_items():
    if current_user.id == 1:
        form = ShopItemsForm()

        if form.validate_on_submit():
            product_name = form.product_name.data
            current_price = form.current_price.data
            previous_price = form.previous_price.data
            in_stock = form.in_stock.data
            flash_sale = form.flash_sale.data

            file = form.product_picture.data
            if not file or not getattr(file, 'filename', ''):
                flash('Please upload a product picture.')
                return render_template('add_shop_items.html', form=form)

            try:
                file_path = save_product_image(file)
            except Exception as upload_err:
                print('Image upload failed:', upload_err)
                flash(f'Image upload failed: {upload_err}')
                return render_template('add_shop_items.html', form=form)

            new_shop_item = Product()
            new_shop_item.product_name = product_name
            new_shop_item.current_price = current_price
            new_shop_item.previous_price = previous_price
            new_shop_item.in_stock = in_stock
            new_shop_item.flash_sale = flash_sale
            new_shop_item.product_picture = file_path

            try:
                db.session.add(new_shop_item)
                db.session.commit()
                flash(f'{product_name} added Successfully')
                return redirect('/shop-items')
            except Exception as e:
                db.session.rollback()
                print(e)
                flash('Product Not Added!!')

        return render_template('add_shop_items.html', form=form)

    return render_template('404.html'), 404


@admin.route('/update-item/<int:item_id>', methods=['GET', 'POST'])
@login_required
def update_item(item_id):
    if current_user.id == 1:
        item_to_update = db.session.get(Product, item_id)
        if not item_to_update:
            return render_template('404.html'), 404

        form = ShopItemsForm()

        form.product_name.render_kw = {'placeholder': item_to_update.product_name}
        form.previous_price.render_kw = {'placeholder': item_to_update.previous_price}
        form.current_price.render_kw = {'placeholder': item_to_update.current_price}
        form.in_stock.render_kw = {'placeholder': item_to_update.in_stock}
        form.flash_sale.render_kw = {'placeholder': item_to_update.flash_sale}

        if request.method == 'GET':
            form.product_name.data = item_to_update.product_name
            form.previous_price.data = item_to_update.previous_price
            form.current_price.data = item_to_update.current_price
            form.in_stock.data = item_to_update.in_stock
            form.flash_sale.data = item_to_update.flash_sale

        if form.validate_on_submit():
            product_name = form.product_name.data
            current_price = form.current_price.data
            previous_price = form.previous_price.data
            in_stock = form.in_stock.data
            flash_sale = form.flash_sale.data

            file = form.product_picture.data
            if file and getattr(file, 'filename', ''):
                try:
                    file_path = save_product_image(file)
                except Exception as upload_err:
                    print('Image upload failed:', upload_err)
                    flash(f'Image upload failed: {upload_err}')
                    return render_template('update_item.html', form=form, item=item_to_update)
            else:
                file_path = item_to_update.product_picture

            try:
                Product.query.filter_by(id=item_id).update(
                    dict(
                        product_name=product_name,
                        current_price=current_price,
                        previous_price=previous_price,
                        in_stock=in_stock,
                        flash_sale=flash_sale,
                        product_picture=file_path,
                    )
                )

                db.session.commit()
                flash(f'{product_name} updated Successfully')
                return redirect('/shop-items')
            except Exception as e:
                db.session.rollback()
                print('Product not Updated', e)
                flash('Item Not Updated!!!')

        return render_template('update_item.html', form=form, item=item_to_update)
    return render_template('404.html'), 404


@admin.route('/shop-items', methods=['GET', 'POST'])
@login_required
def shop_items():
    if current_user.id == 1:
        items = Product.query.order_by(Product.date_added).all()
        return render_template('shop_items.html', items=items)
    return render_template('404.html'), 404


@admin.route('/update-order/<int:order_id>', methods=['GET', 'POST'])
@login_required
def update_order(order_id):
    if current_user.id == 1:
        form = OrderForm()
        order = db.session.get(Order, order_id)
        if not order:
            return render_template('404.html'), 404

        if request.method == 'GET':
            form.order_status.data = order.status

        if form.validate_on_submit():
            status = form.order_status.data
            order.status = status

            try:
                db.session.commit()
                flash(f'Order {order_id} Updated successfully')
                return redirect('/view-orders')
            except Exception as e:
                db.session.rollback()
                print(e)
                flash(f'Order {order_id} not updated')
                return redirect('/view-orders')

        return render_template('order_update.html', form=form, order=order)

    return render_template('404.html'), 404


@admin.route('/delete-item/<int:item_id>', methods=['GET', 'POST'])
@login_required
def delete_item(item_id):
    if current_user.id == 1:
        try:
            item_to_delete = db.session.get(Product, item_id)
            if not item_to_delete:
                flash('Item not found')
                return redirect('/shop-items')

            # Remove any cart references first
            Cart.query.filter_by(product_link=item_id).delete()
            db.session.delete(item_to_delete)
            db.session.commit()
            flash('One Item deleted')
            return redirect('/shop-items')
        except Exception as e:
            db.session.rollback()
            print('Item not deleted', e)
            flash('Item cannot be deleted because it is linked to existing orders.')
        return redirect('/shop-items')

    return render_template('404.html'), 404


@admin.route('/view-orders')
@login_required
def order_view():
    if current_user.id == 1:
        orders = Order.query.order_by(Order.id.desc()).all()
        return render_template('view_orders.html', orders=orders)
    return render_template('404.html'), 404
