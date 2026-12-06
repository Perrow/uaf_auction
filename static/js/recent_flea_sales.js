'use strict';

const recentFleaSales = document.getElementById('recent-flea-sales');

async function refreshRecentFleaSales() {
    try {
        if (!document.hidden) {
            const response = await fetch(recentFleaSales.dataset.refreshUrl, {
                cache: 'no-store',
                redirect: 'error'
            });
            if (response.ok) {
                recentFleaSales.innerHTML = await response.text();
            }
        }
    } catch (error) {
        console.debug('Kunde inte uppdatera senaste loppisförsäljningar.', error);
    } finally {
        window.setTimeout(refreshRecentFleaSales, 10000);
    }
}

if (recentFleaSales) {
    window.setTimeout(refreshRecentFleaSales, 10000);
}
