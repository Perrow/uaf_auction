'use strict';

const sellerTable = document.getElementById('seller_table');
sellerTable.addEventListener('click', event => {
    const row = event.target.closest('[data-seller-row]');
    if (row && !event.target.closest('button')) {
        row.querySelector('button').click();
    }
});

document.addEventListener('click', event => {
    const action = event.target.closest('[data-confirm]');
    if (action && !window.confirm(action.dataset.confirm)) {
        event.preventDefault();
    }
});
