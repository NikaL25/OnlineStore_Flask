$('.plus-cart').click(function(e){
    if (e) e.preventDefault();
    console.log('button clicked');

    var id = $(this).attr('pid').toString();
    var quantity = this.parentNode.children[2];

    $.ajax({
        type: 'GET',
        url: '/pluscart',
        data: {
            cart_id: id
        },
        success: function(data){
            console.log(data);
            if (quantity) quantity.innerText = data.quantity;
            var summaryQty = document.getElementById(`quantity${id}`);
            if (summaryQty) summaryQty.innerText = data.quantity;
            var amountEl = document.getElementById('amount_tt');
            if (amountEl) amountEl.innerText = data.amount;
            var totalEl = document.getElementById('totalamount');
            if (totalEl) totalEl.innerText = data.total;
        }
    });
});


$('.minus-cart').click(function(e){
    if (e) e.preventDefault();
    console.log('button clicked');

    var id = $(this).attr('pid').toString();
    var quantity = this.parentNode.children[2];

    $.ajax({
        type: 'GET',
        url: '/minuscart',
        data: {
            cart_id: id
        },
        success: function(data){
            console.log(data);
            if (quantity) quantity.innerText = data.quantity;
            var summaryQty = document.getElementById(`quantity${id}`);
            if (summaryQty) summaryQty.innerText = data.quantity;
            var amountEl = document.getElementById('amount_tt');
            if (amountEl) amountEl.innerText = data.amount;
            var totalEl = document.getElementById('totalamount');
            if (totalEl) totalEl.innerText = data.total;
        }
    });
});


$('.remove-cart').click(function(e){
    if (e) e.preventDefault();

    var id = $(this).attr('pid').toString();
    var to_remove = this.parentNode.parentNode.parentNode.parentNode;

    $.ajax({
        type: 'GET',
        url: '/removecart',
        data: {
            cart_id: id
        },
        success: function(data){
            var amountEl = document.getElementById('amount_tt');
            if (amountEl) amountEl.innerText = data.amount;
            var totalEl = document.getElementById('totalamount');
            if (totalEl) totalEl.innerText = data.total;
            if (to_remove) to_remove.remove();
            var summaryItem = document.getElementById(`summary-item-${id}`);
            if (summaryItem) summaryItem.remove();
        }
    });
});
