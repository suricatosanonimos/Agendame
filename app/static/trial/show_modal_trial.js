// show_modal_trial.js

// Função responsável por fechar o modal
function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
        modal.classList.remove('show');
        
        // Se for o modal de trial, salva a data/hora em que ele foi fechado
        if (modalId === 'trialUpgradeModal') {
            localStorage.setItem('trial_modal_last_dismissed', Date.now().toString());
        }
    }
}

// Função responsável por abrir o modal
function showTrialUpgradeModal() {
    const modal = document.getElementById('trialUpgradeModal');
    if (modal) {
        modal.classList.add('show');
    }
}

// Verificar se é conta trial e exibir banner
function checkAndShowTrial() {
    let userData = null;
    let isTrialUser = false;
    let daysRemaining = 0;

    // 1. Tentar de agendame_user
    try {
        const storedUser = localStorage.getItem('agendame_user');
        if (storedUser) {
            userData = JSON.parse(storedUser);
            isTrialUser = userData.is_trial === true || userData.is_trial === 'true';
            daysRemaining = parseInt(userData.days_remaining) || 0;
        }
    } catch (e) {
        // Silencioso
    }

    // 2. Fallback se não encontrou
    if (!userData || Object.keys(userData).length === 0) {
        const isTrialFlag = localStorage.getItem('is_trial');
        const daysRemainingStr = localStorage.getItem('days_remaining');

        isTrialUser = isTrialFlag === 'true' || isTrialFlag === '1';
        daysRemaining = daysRemainingStr ? parseInt(daysRemainingStr, 10) : 0;
    }

    const trialBanner = document.getElementById('trialBanner');
    const trialDays = document.getElementById('trialDays');

    if (!trialBanner || !trialDays) {
        return;
    }

    // Mostrar/ocultar banner
    if (isTrialUser) {
        trialBanner.style.display = 'block';
        trialDays.textContent = `${daysRemaining} dias restantes`;

        // Se restam 3 dias ou menos, destacar o banner
        if (daysRemaining <= 3) {
            trialBanner.style.background = 'linear-gradient(135deg, #f59e0b, #fbbf24)';
            trialBanner.style.color = '#000';

            // --- LÓGICA DE PSICOLOGIA DE CONVERSÃO ---
            // Verifica quando o modal foi fechado pela última vez
            const lastDismissed = localStorage.getItem('trial_modal_last_dismissed');
            const oneDayInMs = 24 * 60 * 60 * 1000;
            const shouldShowModal = !lastDismissed || (Date.now() - parseInt(lastDismissed)) > oneDayInMs;

            if (shouldShowModal) {
                if (daysRemaining <= 0) {
                    // Expirou: Bloqueio total
                    setTimeout(() => {
                        showUpgradeModal('Seu período de teste expirou! Faça o upgrade para manter seus agendamentos e clientes salvos.');
                    }, 1000);
                } else {
                    // Faltam poucos dias: Foco no valor e no que ele perde
                    setTimeout(() => {
                        showUpgradeModal(`Faltam apenas ${daysRemaining} dias! Garanta o acesso contínuo à sua agenda e não perca o contato com seus clientes.`);
                    }, 1500);
                }
            }
        }
    } else {
        trialBanner.style.display = 'none';
    }
}

// Função pública para verificar trial
function isTrial() {
    checkAndShowTrial();
}

// Trocar entre tabs
function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.classList.remove('active');
    });

    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('active');
    });

    const selectedTab = document.getElementById(tabId);
    if (selectedTab) {
        selectedTab.classList.add('active');
    }

    const activeBtn = document.querySelector(`[data-tab="${tabId}"]`);
    if (activeBtn) {
        activeBtn.classList.add('active');
    }
}

// Inicializar quando o DOM estiver carregado
function initTrialSystem() {
    checkAndShowTrial();

    const tabButtons = document.querySelectorAll('.tab-btn');
    if (tabButtons.length > 0) {
        tabButtons.forEach(tab => {
            tab.addEventListener('click', function() {
                const tabId = this.getAttribute('data-tab');
                switchTab(tabId);
            });
        });
    }

    const dropdownToggle = document.querySelector('.dropdown-toggle');
    const dropdownMenu = document.querySelector('.dropdown-menu');

    if (dropdownToggle && dropdownMenu) {
        dropdownToggle.addEventListener('click', function(e) {
            e.stopPropagation();
            dropdownMenu.classList.toggle('show');
        });

        document.addEventListener('click', function() {
            dropdownMenu.classList.remove('show');
        });
    }
}

// Função auxiliar para atualizar dados do trial
function updateTrialData(newData) {
    let userData = JSON.parse(localStorage.getItem('agendame_user') || '{}');
    userData = { ...userData, ...newData };

    localStorage.setItem('agendame_user', JSON.stringify(userData));

    if (newData.hasOwnProperty('is_trial')) {
        localStorage.setItem('is_trial', String(newData.is_trial));
    }
    if (newData.hasOwnProperty('days_remaining')) {
        localStorage.setItem('days_remaining', String(newData.days_remaining));
    }

    // Ao atualizar os dados (ex: novo login), removemos o bloqueio para permitir o aviso proativo
    localStorage.removeItem('trial_modal_last_dismissed');

    setTimeout(() => {
        checkAndShowTrial();
    }, 100);

    return userData;
}

// Função para mostrar modal de upgrade com mensagem customizada
function showUpgradeModal(message = null) {
    const modal = document.getElementById('trialUpgradeModal');
    if (!modal) {
        return;
    }

    if (message) {
        const messageElement = modal.querySelector('.modal-message');
        if (messageElement) {
            messageElement.textContent = message;
        }
    }

    modal.classList.add('show');
}

// Adicionar funções ao objeto window para acesso global
window.closeModal = closeModal;
window.showTrialUpgradeModal = showTrialUpgradeModal;
window.isTrial = checkAndShowTrial;
window.switchTab = switchTab;
window.initTrialSystem = initTrialSystem;
window.updateTrialData = updateTrialData;
window.showUpgradeModal = showUpgradeModal;

// Inicializar quando o DOM estiver carregado
document.addEventListener('DOMContentLoaded', function() {
    setTimeout(() => {
        initTrialSystem();

        const closeBannerBtn = document.getElementById('closeTrialBanner');
        if (closeBannerBtn) {
            closeBannerBtn.addEventListener('click', function() {
                const trialBanner = document.getElementById('trialBanner');
                if (trialBanner) {
                    trialBanner.style.display = 'none';
                }
            });
        }

        const modals = document.querySelectorAll('.modal');
        modals.forEach(modal => {
            modal.addEventListener('click', function(e) {
                if (e.target === this) {
                    closeModal(modal.id);
                }
            });
        });

        const closeButtons = document.querySelectorAll('.modal .close');
        closeButtons.forEach(button => {
            button.addEventListener('click', function() {
                const modal = this.closest('.modal');
                if (modal) {
                    closeModal(modal.id);
                }
            });
        });

        setTimeout(checkAndShowTrial, 1000);

    }, 100);
});

// Verificar trial periodicamente (a cada 30 segundos)
setInterval(() => {
    checkAndShowTrial();
}, 30000);

// Função para lidar com upgrade do trial
window.handleTrialUpgrade = function() {
    closeModal('trialUpgradeModal');

    if (window.showAlert) {
        window.showAlert('Redirecionando para página de upgrade...', 'info');
    }

    setTimeout(() => {
        window.open('https://agendame.onrender.com/', '_blank');
    }, 1000);
};