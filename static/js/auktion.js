document.addEventListener('DOMContentLoaded', function () {
    'use strict';

    const postIdInput = document.getElementById('post_id');
    const priceInput = document.getElementById('price');
    const submitButton = document.getElementById('submit');
    const auctionForm = document.getElementById('auction_form');
    const displayCurrentPost = document.getElementById('display-current-post');
    let lastSubmittedPost = sessionStorage.getItem('auctionLastSubmittedPost') || '';

    function setText(id, value) {
        document.getElementById(id).textContent = value == null ? '' : value;
    }

    function clearPostDetails() {
        renderSpeciesInfo('auction_species');
        ['scientific_name', 'min_price', 'plain_name', 'description', 'seller_name',
            'type', 'sold', 'checked_in', 'closed'].forEach(function (id) {
            setText(id, '');
        });
    }

    async function loadPostDetails() {
        const postId = postIdInput.value.trim();

        if (postId === '') {
            clearPostDetails();
            setText('error', '');
            priceInput.value = '';
            return;
        }

        try {
            const response = await fetch('json/' + encodeURIComponent(postId) + '/announcer', {
                headers: { 'Accept': 'application/json' }
            });

            if (!response.ok) {
                throw new Error('HTTP ' + response.status);
            }

            const data = await response.json();
            if (postIdInput.value.trim() !== postId) {
                return;
            }

            if (Object.prototype.hasOwnProperty.call(data, 'error')) {
                clearPostDetails();
                setText('error', 'POSTEN FINNS INTE I DATABASEN');
                return;
            }

            setText('scientific_name', data.scientific_name);
            setText('min_price', data.minimum_price);
            setText('plain_name', data.plain_name);
            setText('description', data.description);
            renderSpeciesInfo('auction_species', data.species, true);
            setText('seller_name', data.name);
            setText('type', data.type !== 'auction' ? 'Ej registrerad som auktionsgods' : '');
            setText('checked_in', data.is_checked_in !== 'yes' ? 'Ej incheckad post' : '');
            setText('closed', data.is_closed === 'yes' ? 'Säljaren är stängd' : '');

            if (data.sold_on !== null && data.sold_on !== 'unsold') {
                setText('sold', 'Redan sålt');
                priceInput.value = data.sold_price;
            } else {
                setText('sold', '');
                priceInput.value = '';
            }

            setText('error', '');
        } catch (error) {
            clearPostDetails();
            setText('error', 'INGET POST ID GAVS');
            console.error('Postuppslag misslyckades:', error);
        }
    }

    async function refreshDisplayState() {
        try {
            const response = await fetch('json_display_state', {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: { 'Accept': 'application/json' }
            });
            if (!response.ok) {
                throw new Error('HTTP ' + response.status);
            }

            const data = await response.json();
            const currentPost = data.post_id == null ? '' : String(data.post_id);
            displayCurrentPost.textContent = currentPost || 'Ingen post';

            if (!currentPost) {
                return;
            }

            if (lastSubmittedPost && currentPost === lastSubmittedPost) {
                return;
            }

            if (lastSubmittedPost && currentPost !== lastSubmittedPost) {
                lastSubmittedPost = '';
                sessionStorage.removeItem('auctionLastSubmittedPost');
            }

            if (postIdInput.value.trim() === '') {
                postIdInput.value = currentPost;
                await loadPostDetails();
                priceInput.focus();
            }
        } catch (error) {
            console.error('Kunde inte hämta aktuell displaypost:', error);
            displayCurrentPost.textContent = 'Kunde inte hämtas';
        }
    }

    postIdInput.addEventListener('blur', loadPostDetails);

    submitButton.addEventListener('click', function (event) {
        if (postIdInput.value === '') {
            return;
        }

        const price = priceInput.value.trim();
        const isNumeric = price !== '' && Number.isFinite(Number(price));

        if (isNumeric) {
            setText('error', '');
            return;
        }

        setText('error', 'Pris måste ges');
        event.preventDefault();
    });

    auctionForm.addEventListener('submit', function () {
        const postId = postIdInput.value.trim();
        if (postId) {
            sessionStorage.setItem('auctionLastSubmittedPost', postId);
        }
    });

    refreshDisplayState();
    window.setInterval(refreshDisplayState, 3000);
});
