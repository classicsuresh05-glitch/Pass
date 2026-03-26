document.addEventListener('DOMContentLoaded', () => {
    console.log('E-Pass System Initialized');
});

function showQR(passId, zone) {
    let modal = document.getElementById('qr-modal');
    if (!modal) modal = createQRModal();
    
    modal.querySelector('.qr-title').innerText = `Digital Pass: #PASS-${passId}`;
    modal.querySelector('.qr-body').innerText = `Authorized for: ${zone}`;
    modal.style.display = 'block';
}

function createQRModal() {
    const div = document.createElement('div');
    div.id = 'qr-modal';
    div.className = 'glass-card';
    div.style.cssText = 'display:none; position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%); z-index: 1002; padding: 2rem; width: 320px; text-align: center; border: 2px solid var(--primary);';
    
    // Generate a pseudo-random checkerboard pattern for the "QR"
    let cells = '';
    for(let i=0; i<400; i++) {
        cells += `<div style="background: ${Math.random() > 0.4 ? 'black' : 'white'}; width: 100%; height: 100%;"></div>`;
    }

    div.innerHTML = `
        <h3 class="qr-title" style="margin-bottom: 1rem; color: var(--primary);"></h3>
        <div style="background: #000; width: 200px; height: 200px; margin: 0 auto 1.5rem; display: grid; grid-template-columns: repeat(20, 1fr); padding: 5px; border: 4px solid #000;">
            ${cells}
        </div>
        <p class="qr-body" style="margin-bottom: 1.5rem; font-weight: 500; font-size: 0.9rem; color: var(--secondary);"></p>
        <button onclick="document.getElementById('qr-modal').style.display='none'" class="btn btn-primary" style="width: 100%;">Deactivate View</button>
    `;
    document.body.appendChild(div);
    return div;
}
