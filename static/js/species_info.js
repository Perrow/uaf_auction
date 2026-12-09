'use strict';

function renderSpeciesInfo(elementId, info, internal = false) {
    const element = document.getElementById(elementId);
    element.replaceChildren();
    info = info ?? {};
    const format = (value) => value.toLocaleString('sv-SE', { maximumFractionDigits: 4 });
    const details = [];
    if (info.adult_size_cm != null) {
        details.push(`Vuxenstorlek upp till ${format(info.adult_size_cm)} cm`);
    }
    if (info.minimum_tank_l != null) {
        details.push(`Akvarium från ${format(info.minimum_tank_l)} l`);
    }
    const low = info.temperature_min_c;
    const high = info.temperature_max_c;
    if (low != null && high != null && low !== high) {
        details.push(`Temperatur ${format(low)}–${format(high)} °C`);
    } else if (low != null) {
        details.push(`Temperatur ${high == null ? 'från ' : ''}${format(low)} °C`);
    } else if (high != null) {
        details.push(`Temperatur upp till ${format(high)} °C`);
    }

    const lines = [
        details.join(' · '),
        info.public_notes,
        info.sources && `Källor: ${info.sources}`,
        internal && info.announcer_notes && `Utroparkommentar: ${info.announcer_notes}`
    ];
    for (const line of lines.filter(Boolean)) {
        const paragraph = document.createElement('p');
        paragraph.className = 'mb-1 text-break';
        paragraph.textContent = line;
        element.append(paragraph);
    }
    element.classList.toggle('d-none', element.childElementCount === 0);
}
