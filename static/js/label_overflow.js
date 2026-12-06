'use strict';

function installLabelOverflowWarning(form, validate, message) {
    const dialog = document.getElementById('label-overflow-dialog');
    const feeFormat = new Intl.NumberFormat('sv-SE');
    let waiting = false;
    let allowNextSubmit = false;
    let submitting = false;

    function choose(preview, title) {
        const modal = bootstrap.Modal.getOrCreateInstance(dialog);
        dialog.querySelector('#label-overflow-post').textContent = title;
        dialog.querySelector('#label-overflow-ordinary').src = `data:image/png;base64,${preview.ordinary}`;
        dialog.querySelector('#label-overflow-extra').src = `data:image/png;base64,${preview.extra}`;
        dialog.querySelector('#label-overflow-fee').textContent = feeFormat.format(preview.fee);
        dialog.querySelector('#label-overflow-number').hidden = !preview.provisional_number;

        return new Promise(resolve => {
            let choice = null;
            const onChoice = event => {
                const button = event.target.closest('[data-label-choice]');
                if (button) {
                    choice = button.dataset.labelChoice;
                    modal.hide();
                }
            };
            dialog.addEventListener('click', onChoice);
            dialog.addEventListener('shown.bs.modal', () => {
                dialog.querySelector('.btn-close').focus();
            }, { once: true });
            dialog.addEventListener('hidden.bs.modal', () => {
                dialog.removeEventListener('click', onChoice);
                resolve(choice);
            }, { once: true });
            modal.show();
        });
    }

    function draftRows(data) {
        const postId = data.get('post_id') || '';
        const sellerId = data.get('seller_select') || '';
        const types = postId ? [data.get('master_type')] : data.getAll('type');
        const scientificNames = data.getAll('sciname');
        const plainNames = data.getAll('popname');
        const descriptions = data.getAll('description');
        const minPrices = data.getAll('min_price');
        const fixedPrices = data.getAll('fixed_price');
        return types.map((type, index) => {
            const checkbox = postId ? 'extra_label' : `extra_label_${index}`;
            return {
                title: postId ? `Post ${postId}` : `Post ${index + 1}`,
                checkbox,
                active: postId || sellerId || scientificNames[index] || plainNames[index],
                fields: {
                    post_id: postId,
                    seller_id: sellerId,
                    type,
                    sciname: scientificNames[index] || '',
                    popname: plainNames[index] || '',
                    description: descriptions[index] || '',
                    min_price: minPrices[index] || '',
                    fixed_price: fixedPrices[index] || ''
                }
            };
        });
    }

    form.addEventListener('submit', async event => {
        if (allowNextSubmit) {
            allowNextSubmit = false;
            submitting = true;
            return;
        }
        event.preventDefault();
        if (waiting || submitting || !validate()) {
            return;
        }

        const formData = new FormData(form);
        const snapshot = JSON.stringify(Array.from(formData.entries()));
        const candidates = draftRows(formData).filter(row =>
            row.active && row.fields.description && !formData.has(row.checkbox)
        );
        waiting = true;
        const selections = [];
        try {
            for (const row of candidates) {
                const response = await fetch(dialog.dataset.previewUrl, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                    body: JSON.stringify(row.fields)
                });
                if (!response.ok) {
                    throw new Error('Label preview failed');
                }
                const preview = await response.json();
                if (preview.overflow) {
                    const choice = await choose(preview, row.title);
                    if (choice === null) {
                        event.submitter?.focus();
                        return;
                    }
                    if (choice === 'with') {
                        selections.push(row.checkbox);
                    }
                }
            }

            // Do not save new text that was entered while a draft was being checked.
            if (snapshot !== JSON.stringify(Array.from(new FormData(form).entries()))) {
                message.className = 'alert alert-info mb-3';
                message.textContent = 'Formuläret ändrades. Tryck på Spara igen.';
                return;
            }
            selections.forEach(name => { form.elements[name].checked = true; });
            allowNextSubmit = true;
            form.requestSubmit(event.submitter || undefined);
        } catch {
            allowNextSubmit = false;
            message.className = 'alert alert-danger mb-3';
            message.textContent = 'Etikettförhandsvisningen kunde inte hämtas. Försök igen.';
        } finally {
            waiting = false;
        }
    });
}
