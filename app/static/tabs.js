// tabs.js - Gerenciamento otimizado de tabs

// ================================
// CACHE E ESTADO
// ================================
let tabsCache = {
    buttons: null,
    contents: null,
    lastActiveTab: null
};

let isTabsInitialized = false;

// Controle de carregamento (evita cliques duplos simultâneos)
const isLoadingTab = {
    dashboard: false,
    appointments: false,
    services: false,
    clients: false,
    company: false
};

// ================================
// INICIALIZAÇÃO
// ================================

/**
 * Inicializa o sistema de tabs
 */
export function initTabs() {
    if (isTabsInitialized) {
        console.log('ℹ️ Tabs já inicializadas.');
        return;
    }

    console.time('🎯 Inicialização de tabs');

    // Cache de elementos
    tabsCache.buttons = document.querySelectorAll('.tab-btn');
    tabsCache.contents = document.querySelectorAll('.tab-content');

    // Delegação de eventos (só adiciona uma vez)
    document.addEventListener('click', handleTabClick);

    isTabsInitialized = true;
    console.timeEnd('🎯 Inicialização de tabs');
}

/**
 * Manipulador de click para tabs
 */
function handleTabClick(e) {
    const tabBtn = e.target.closest('.tab-btn');
    if (!tabBtn) return;

    e.preventDefault();

    const tabId = tabBtn.dataset.tab;
    if (tabId) {
        switchTab(tabId);
    }
}

// ================================
// TROCA DE ABA
// ================================

/**
 * Alterna entre tabs de forma otimizada
 */
export function switchTab(tabId) {
    if (!tabId) return;
    
    // Se clicar na mesma aba, não faz nada
    if (tabsCache.lastActiveTab === tabId) return;

    console.time(`🔄 Mudança para tab: ${tabId}`);

    // Atualizar cache
    tabsCache.lastActiveTab = tabId;

    // Atualizar UI
    updateTabUI(tabId);

    // Carregar dados da tab (lazy loading)
    loadTabData(tabId).then(() => {
        console.timeEnd(`🔄 Mudança para tab: ${tabId}`);
    });
}

/**
 * Atualiza a UI das tabs
 */
function updateTabUI(activeTabId) {
    if (!tabsCache.buttons || !tabsCache.contents) {
        // Se o cache estiver vazio, atualiza
        refreshTabCache();
    }

    // Atualizar botões
    tabsCache.buttons.forEach(tab => {
        tab.classList.toggle('active', tab.dataset.tab === activeTabId);
    });

    // Atualizar conteúdos
    tabsCache.contents.forEach(content => {
        const contentId = content.id.replace('Tab', '');
        content.classList.toggle('active', contentId === activeTabId);
    });
}

// ================================
// LAZY LOADING (CARREGAR DADOS)
// ================================

/**
 * Carrega os dados da tab selecionada
 */
async function loadTabData(tabId) {
    // Previne múltiplos cliques simultâneos na mesma aba
    if (isLoadingTab[tabId]) return;
    isLoadingTab[tabId] = true;

    try {
        switch(tabId) {
            case 'dashboard':
                // O dashboard normalmente é carregado pelo main.js ou home.js
                await loadTabModule('dashboard', './home.js', 'refreshDashboard');
                break;

            case 'appointments':
                await loadTabModule('appointments', './appointments.js', 'loadAppointments');
                break;

            case 'services':
                await loadTabModule('services', './services.js', 'loadServices');
                break;

            case 'clients':
                await loadTabModule('clients', './clients.js', 'loadClients');
                break;

            case 'company':
                await loadTabModule('company', './company.js', 'loadCompanyData');
                break;

            default:
                console.warn(`Tab desconhecida: ${tabId}`);
        }
    } catch (error) {
        console.error(`Erro ao carregar tab ${tabId}:`, error);
    } finally {
        isLoadingTab[tabId] = false;
    }
}

/**
 * Importa dinamicamente o módulo e executa a função
 */
async function loadTabModule(tabKey, modulePath, functionName) {
    try {
        // console.log(`📦 Carregando módulo para ${tabKey}...`);
        
        const module = await import(modulePath);
        
        if (module[functionName]) {
            return await module[functionName]();
        }
        
        return null;
    } catch (error) {
        console.error(`Erro ao carregar módulo ${modulePath}:`, error);
        return null;
    }
}

// ================================
// FUNÇÕES AUXILIARES
// ================================

/**
 * Retorna a tab ativa atual
 */
export function getActiveTab() {
    return tabsCache.lastActiveTab;
}

/**
 * Verifica se uma tab está visível
 */
export function isTabVisible(tabId) {
    const tabContent = document.getElementById(`${tabId}Tab`);
    return tabContent?.classList.contains('active') || false;
}

/**
 * Atualiza o cache de tabs (útil após mudanças dinâmicas no DOM)
 */
export function refreshTabCache() {
    tabsCache.buttons = document.querySelectorAll('.tab-btn');
    tabsCache.contents = document.querySelectorAll('.tab-content');
}

/**
 * Adiciona indicador de notificação a uma tab
 */
export function addTabBadge(tabId, count, type = 'info') {
    const tabBtn = document.querySelector(`.tab-btn[data-tab="${tabId}"]`);
    if (!tabBtn) return false;

    const existingBadge = tabBtn.querySelector('.tab-badge');
    if (existingBadge) {
        existingBadge.remove();
    }

    if (count > 0) {
        const badge = document.createElement('span');
        badge.className = `tab-badge badge-${type}`;
        badge.textContent = count > 99 ? '99+' : count;
        badge.title = `${count} ${count === 1 ? 'notificação' : 'notificações'}`;

        tabBtn.appendChild(badge);
    }

    return true;
}

// ================================
// INICIALIZAÇÃO AUTOMÁTICA
// ================================

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initTabs);
} else {
    setTimeout(initTabs, 0);
}

// ================================
// EXPORTAÇÕES PARA ESCOPO GLOBAL
// ================================

window.switchTab = switchTab;
window.getActiveTab = getActiveTab;
window.addTabBadge = addTabBadge;