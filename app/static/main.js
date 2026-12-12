// main.js - Arquivo principal

// ================================
// IMPORTAÇÕES
// ================================
import { appState } from './appState.js';
import { closeModal, debounce, setLoading, showAlert } from './utils.js';

// Lazy imports para módulos pesados
let homeModule = null;
let appointmentsModule = null;
let servicesModule = null;
let clientsModule = null;
let companyModule = null;

// ================================
// VARIÁVEIS GLOBAIS
// ================================
let isInitialized = false;
let eventListenersSetup = false;
let loadControllers = {};
const INITIAL_LOAD_DELAY = 100;

let tabObserver = null;

// ================================
// INICIALIZAÇÃO PRINCIPAL
// ================================
async function initialize() {
    // Só roda no dashboard
    if (!window.location.pathname.includes('/agendame/dashboard')) {
        return;
    }

    try {
        // 1. O auth.js já cuida de validar a sessão via cookie.
        // Aqui apenas esperamos ele terminar (se ele existir).
        if (typeof window.initAuth === 'function') {
            await window.initAuth();
        }

        // 2. Verifica se o usuário foi carregado no appState
        const userData = localStorage.getItem('agendame_user');
        if (!userData) {
            // Se não tem usuário, o auth.js provavelmente já redirecionou.
            return;
        }

        // 3. Configura nome inicial
        try {
            const user = JSON.parse(userData);
            const nameElement = document.getElementById('userName');
            if (nameElement) {
                nameElement.textContent = user.username || user.email || 'Usuário';
            }
        } catch (e) {
            console.error('Erro ao carregar dados do usuário:', e);
        }

        // 4. Inicializa a aplicação
        setTimeout(() => {
            initializeApp().catch(console.error);
        }, INITIAL_LOAD_DELAY);

    } catch (error) {
        console.error('Erro crítico na inicialização:', error);
        showAlert('❌ Erro ao carregar aplicação', 'error');
    }
}

/**
 * Inicializa a aplicação (dados, eventos, dashboard)
 */
async function initializeApp() {
    if (isInitialized) return;

    console.time('🚀 Inicialização completa');

    // Configurar listeners
    setupOptimizedEventListeners();

    // Carregar dados críticos
    await loadCriticalData();

    isInitialized = true;
    console.timeEnd('🚀 Inicialização completa');
}

/**
 * Carrega dados críticos
 */
async function loadCriticalData() {
    const shouldShowLoading = document.querySelector('#loadingOverlay')?.style.display === 'none';
    if (shouldShowLoading) setLoading(true);

    try {
        // 1. Dashboard (prioridade máxima)
        await loadAndInitDashboard();

        // 2. Dados essenciais (com timeout para não travar)
        await Promise.race([
            loadEssentialData(),
            new Promise(resolve => setTimeout(resolve, 3000))
        ]);
    } finally {
        if (shouldShowLoading) setLoading(false);
    }
}

async function loadAndInitDashboard() {
    if (!homeModule) {
        homeModule = await import('./home.js');
    }

    homeModule.initDashboard();

    if (homeModule.updateAllCounts) {
        setTimeout(() => {
            homeModule.updateAllCounts();
        }, 100);
    }
}

async function loadEssentialData() {
    const promises = [
        loadServicesData(),
        loadTodaysAppointments()
    ];

    await Promise.allSettled(promises);
}

async function loadServicesData() {
    if (!servicesModule) {
        servicesModule = await import('./services.js');
    }
    if (appState.services && appState.services.length > 0) {
        return appState.services;
    }
    return servicesModule.loadServices();
}

async function loadTodaysAppointments() {
    if (!appointmentsModule) {
        appointmentsModule = await import('./appointments.js');
    }
    // A rota de agendamentos já está configurada no dashboard.js
    // Aqui carregamos apenas um refresh básico
    return appointmentsModule.loadAppointments({});
}

// ================================
// CONFIGURAÇÃO DE EVENTOS
// ================================
function setupOptimizedEventListeners() {
    if (eventListenersSetup) return;

    document.addEventListener('click', handleDocumentClick, { passive: true });
    document.addEventListener('change', handleDocumentChange, { passive: true });
    document.addEventListener('submit', handleDocumentSubmit, { passive: true });

    setupTabObserver();
    eventListenersSetup = true;
}

function setupTabObserver() {
    const tabContents = document.querySelectorAll('.tab-content');

    tabObserver = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const tabId = entry.target.id.replace('Tab', '');
                loadTabOnDemand(tabId);
                tabObserver.unobserve(entry.target);
            }
        });
    }, { threshold: 0.1 });

    tabContents.forEach(tab => {
        if (!tab.classList.contains('active')) {
            tabObserver.observe(tab);
        }
    });
}

async function loadTabOnDemand(tabId) {
    if (loadControllers[tabId]) {
        loadControllers[tabId].abort();
    }

    const controller = new AbortController();
    loadControllers[tabId] = controller;

    try {
        switch(tabId) {
            case 'appointments':
                const appointmentsMod = await import('./appointments.js');
                await appointmentsMod.loadAppointments();
                break;

            case 'services':
                // Já carregado no loadEssentialData
                break;

            case 'clients':
                const clientsMod = await import('./clients.js');
                await clientsMod.loadClients();
                break;

            case 'company':
                // CORREÇÃO: O arquivo é companyTab.js e a função é loadCompanyData
                const companyMod = await import('./company.js');
                await companyMod.loadCompanyData();
                if (companyMod.initCompanyTab) {
                    companyMod.initCompanyTab();
                }
                break;
        }
    } catch (error) {
        if (error.name !== 'AbortError') {
            console.warn(`Erro ao carregar tab ${tabId}:`, error);
            showAlert(`⚠️ Erro ao carregar aba ${tabId}`, 'warning');
        }
    } finally {
        if (loadControllers[tabId] === controller) {
            delete loadControllers[tabId];
        }
    }
}

function handleDocumentClick(e) {
    const target = e.target;

    // Tabs
    if (target.closest('.tab-btn')) {
        const tabBtn = target.closest('.tab-btn');
        const tabId = tabBtn?.dataset?.tab;
        if (tabId) {
            e.preventDefault();
            switchTabOptimized(tabId);
        }
        return;
    }

    // Fechar modal
    if (target.classList.contains('modal')) {
        target.classList.remove('show');
        return;
    }

    // Botão de logout
    if (target.closest('#logoutBtn') || target.closest('[onclick*="logout"]')) {
        e.preventDefault();
        handleLogout();
        return;
    }
}

function handleDocumentChange(e) {
    const target = e.target;

    if (target.id === 'appointmentDateFilter') {
        debouncedLoadAppointments({ date: target.value });
    }
}

function handleDocumentSubmit(e) {
    e.preventDefault();
    const form = e.target;

    switch(form.id) {
        case 'newServiceForm':
            handleNewServiceSubmit(form);
            break;
        case 'newAppointmentForm':
            handleNewAppointmentSubmit(form);
            break;
    }
}

async function handleLogout() {
    if (!confirm('🚪 Deseja sair da sua conta?')) return;

    try {
        // Usa o cookie HttpOnly para fazer logout no backend
        const API_BASE_URL = window.location.origin + '/';
        await fetch(`${API_BASE_URL}auth/logout`, {
            method: 'GET',
            credentials: 'include'
        });
    } catch (error) {
        console.warn('⚠️ Erro na chamada de logout:', error);
    } finally {
        // Limpa o localStorage (o backend já limpou o cookie)
        localStorage.clear();
        sessionStorage.clear();

        setTimeout(() => {
            window.location.href = '/login?success=Logout realizado com sucesso';
        }, 500);
    }
}

// ================================
// FUNÇÕES DE INTERFACE
// ================================
function switchTabOptimized(tabId) {
    if (!tabId) return;

    document.querySelectorAll('.tab-btn').forEach(tab => {
        tab.classList.toggle('active', tab.dataset.tab === tabId);
    });

    document.querySelectorAll('.tab-content').forEach(content => {
        const isActive = content.id === `${tabId}Tab`;
        content.classList.toggle('active', isActive);

        if (isActive && tabObserver) {
            tabObserver.unobserve(content);
        }
    });

    setTimeout(() => {
        loadTabOnDemand(tabId).catch(() => {});
    }, 50);
}

async function handleNewServiceSubmit(form) {
    if (!servicesModule) {
        servicesModule = await import('./services.js');
    }

    const formData = new FormData(form);
    const serviceData = Object.fromEntries(formData.entries());

    try {
        await servicesModule.saveNewService(serviceData);
        form.reset();
        closeModal('newServiceModal');
        showAlert('✅ Serviço criado com sucesso!', 'success');
    } catch (error) {
        showAlert('❌ Erro ao criar serviço', 'error');
    }
}

async function handleNewAppointmentSubmit(form) {
    if (!appointmentsModule) {
        appointmentsModule = await import('./appointments.js');
    }

    const formData = new FormData(form);
    const appointmentData = Object.fromEntries(formData.entries());

    try {
        await appointmentsModule.saveNewAppointment(appointmentData);
        form.reset();
        closeModal('newAppointmentModal');
        showAlert('✅ Agendamento criado com sucesso!', 'success');
    } catch (error) {
        showAlert('❌ Erro ao criar agendamento', 'error');
    }
}

// ================================
// FUNÇÕES AUXILIARES E DEBOUNCE
// ================================
const debouncedRefreshData = debounce(async function refreshData() {
    try {
        const activeTab = document.querySelector('.tab-content.active')?.id.replace('Tab', '');
        const updates = [];

        if (homeModule?.refreshDashboard) {
            updates.push(homeModule.refreshDashboard());
        }

        switch(activeTab) {
            case 'appointments':
                updates.push(loadAllAppointments());
                break;
            case 'services':
                updates.push(loadServicesData());
                break;
            case 'clients':
                updates.push(loadAllClients());
                break;
        }

        await Promise.allSettled(updates);
        showAlert('✅ Dados atualizados!', 'success', 3000);
    } catch (error) {
        showAlert('⚠️ Erro ao atualizar dados', 'warning', 3000);
    }
}, 500);

async function loadAllAppointments() {
    if (!appointmentsModule) {
        appointmentsModule = await import('./appointments.js');
    }
    return appointmentsModule.loadAppointments();
}

async function loadAllClients() {
    if (!clientsModule) {
        clientsModule = await import('./clients.js');
    }
    return clientsModule.loadClients();
}

const debouncedLoadAppointments = debounce((filters) => {
    if (appointmentsModule?.loadAppointments) {
        appointmentsModule.loadAppointments(filters);
    }
}, 300);

// ================================
// MANIPULADOR DE ERROS
// ================================
window.addEventListener('error', (e) => {
    console.error('💥 Erro:', e.error?.message || e.message);
}, false);

window.addEventListener('unhandledrejection', (e) => {
    console.error('💥 Promise rejeitada:', e.reason);
}, false);

// ================================
// INICIALIZAÇÃO
// ================================
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initialize);
} else {
    setTimeout(initialize, 0);
}

// ================================
// EXPORTAÇÕES
// ================================
window.switchTab = switchTabOptimized;
window.refreshData = debouncedRefreshData;
window.closeModal = closeModal;
window.showAlert = showAlert;

window.openNewServiceModal = async function() {
    if (!servicesModule) {
        servicesModule = await import('./services.js');
    }
    if (servicesModule.openNewServiceModal) {
        servicesModule.openNewServiceModal();
    }
};

window.openNewAppointmentModal = async function() {
    if (!appointmentsModule) {
        appointmentsModule = await import('./appointments.js');
    }
    if (appointmentsModule.openNewAppointmentModal) {
        appointmentsModule.openNewAppointmentModal();
    }
};

// Cleanup ao sair da página
window.addEventListener('beforeunload', () => {
    Object.values(loadControllers).forEach(controller => {
        if (controller && typeof controller.abort === 'function') {
            controller.abort();
        }
    });

    if (tabObserver) {
        tabObserver.disconnect();
    }
});
