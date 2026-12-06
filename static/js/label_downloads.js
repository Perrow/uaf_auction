'use strict';

document.querySelectorAll('[data-label-download-scope]').forEach(scope => {
    const status = scope.querySelector('[data-label-status]');
    const message = status.querySelector('[data-label-status-text]');
    const actions = status.querySelector('[data-label-confirm-actions]');
    const mark = status.querySelector('[data-label-mark]');
    const decline = status.querySelector('[data-label-decline]');
    let token = null;
    let busy = false;

    function showStatus(text, style) {
        status.classList.remove('d-none', 'alert-secondary', 'alert-success', 'alert-danger', 'alert-info');
        status.classList.add(style);
        message.textContent = text;
        actions.classList.toggle('d-none', !token);
    }

    scope.querySelectorAll('.js-label-pdf').forEach(link => {
        link.addEventListener('click', async event => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
                return;
            }
            event.preventDefault();
            if (busy) {
                return;
            }
            busy = true;
            token = null;
            actions.classList.add('d-none');
            link.setAttribute('aria-busy', 'true');
            try {
                const response = await fetch(link.href, {
                    cache: 'no-store',
                    headers: { Accept: 'application/pdf' }
                });
                if (!response.ok || !response.headers.get('Content-Type')?.startsWith('application/pdf')) {
                    throw new Error('PDF download failed');
                }

                const objectUrl = URL.createObjectURL(await response.blob());
                const download = document.createElement('a');
                download.href = objectUrl;
                download.download = 'labels.pdf';
                document.body.appendChild(download);
                download.click();
                download.remove();
                window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);

                token = response.headers.get('X-Label-Download-Token');
                if (token) {
                    showStatus(`PDF med ${link.dataset.labelKind} har hämtats. Vill du markera etiketterna i filen som utskrivna?`, 'alert-secondary');
                } else {
                    showStatus('PDF-filen innehåller inga etiketter att markera som utskrivna.', 'alert-info');
                }
            } catch {
                showStatus('Kunde inte hämta etikett-PDF:en.', 'alert-danger');
            } finally {
                busy = false;
                link.removeAttribute('aria-busy');
            }
        });
    });

    mark.addEventListener('click', async () => {
        if (!token || busy) {
            return;
        }
        busy = true;
        mark.disabled = true;
        decline.disabled = true;
        try {
            const response = await fetch(status.dataset.confirmUrl, {
                method: 'POST',
                cache: 'no-store',
                body: new URLSearchParams({ download_token: token })
            });
            if (response.status === 409) {
                token = null;
                showStatus('Hämta PDF-filen igen för att markera etiketterna som utskrivna.', 'alert-info');
            } else if (response.status === 204) {
                token = null;
                showStatus('Etiketterna har markerats som utskrivna.', 'alert-success');
            } else {
                throw new Error('Print confirmation failed');
            }
        } catch {
            showStatus('Kunde inte markera etiketterna som utskrivna.', 'alert-danger');
        } finally {
            busy = false;
            mark.disabled = false;
            decline.disabled = false;
        }
    });

    decline.addEventListener('click', () => {
        token = null;
        showStatus('Utskriftsstatusen är oförändrad.', 'alert-info');
    });
});
