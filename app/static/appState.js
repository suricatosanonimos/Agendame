// appState.js

/**
 * Estado global da aplicação.
 * Todos os dados são centralizados aqui para evitar chamadas duplicadas à API.
 */
export const appState = {
    // ==========================================
    // AUTENTICAÇÃO
    // ==========================================
    // Nota: O token agora é um Cookie HttpOnly e não pode ser lido pelo JS.
    // A autenticação é gerenciada automaticamente pelo navegador.

    // ==========================================
    // USUÁRIO E EMPRESA
    // ==========================================
    user: (() => {
        try {
            const userData = localStorage.getItem('agendame_user');
            return userData ? JSON.parse(userData) : null;
        } catch {
            return null;
        }
    })(),

    company: (() => {
        try {
            const companyData = localStorage.getItem('agendame_company');
            return companyData ? JSON.parse(companyData) : null;
        } catch {
            return null;
        }
    })(),

    // O slug agora é derivado do usuário (ou da empresa, caso o usuário não tenha)
    companySlug: (() => {
        try {
            const userData = localStorage.getItem('agendame_user');
            if (userData) {
                const parsed = JSON.parse(userData);
                return parsed.slug || parsed.business_slug || null;
            }
            const companyData = localStorage.getItem('agendame_company');
            if (companyData) {
                return JSON.parse(companyData).slug || null;
            }
            return null;
        } catch {
            return null;
        }
    })(),

    // Informações detalhadas da empresa (para compatibilidade com módulos antigos)
    companyInfo: (() => {
        try {
            const companyInfo = localStorage.getItem('agendame_company_info');
            return companyInfo ? JSON.parse(companyInfo) : null;
        } catch {
            return null;
        }
    })(),

    // ==========================================
    // DADOS DA APLICAÇÃO (POPULADOS VIA API)
    // ==========================================
    services: [],
    clients: [],
    appointments: [],
    todayAppointments: [],
    upcomingAppointments: [], // Usado pelo dashboard.js e home.js

    // Estatísticas globais (vindas de /dashboard/stats)
    stats: {
        today_revenue: 0,
        today_appointments: 0,
        total_clients: 0,
        total_services: 0
    },

    // ==========================================
    // CONTROLE DE UI E ESTADO
    // ==========================================
    isLoading: false,
    dashboardRefreshInterval: null,
    lastAppointmentCheck: 0,

    // ==========================================
    // MÉTODOS UTILITÁRIOS
    // ==========================================
    
    /**
     * Atualiza os dados do usuário e salva no localStorage para persistência
     */
    setUser(userData) {
        this.user = { ...this.user, ...userData };
        localStorage.setItem('agendame_user', JSON.stringify(this.user));
        
        // Atualiza o slug dinamicamente se o usuário tiver um
        if (userData.slug || userData.business_slug) {
            this.companySlug = userData.slug || userData.business_slug;
        }
    },

    /**
     * Limpa o estado da aplicação no logout
     */
    clear() {
        this.user = null;
        this.company = null;
        this.companyInfo = null;
        this.companySlug = null;
        this.services = [];
        this.clients = [];
        this.appointments = [];
        this.todayAppointments = [];
        this.upcomingAppointments = [];
        this.stats = { today_revenue: 0, today_appointments: 0, total_clients: 0, total_services: 0 };
        this.isLoading = false;
        
        localStorage.removeItem('agendame_user');
        localStorage.removeItem('agendame_company');
        localStorage.removeItem('agendame_company_info');
    }
};

/**
 * Helper para debug no console
 */
export function logAppState() {
    console.log('=== APP STATE ===');
    console.log('👤 User:', appState.user);
    console.log('🏢 Company:', appState.company);
    console.log('🔗 Slug:', appState.companySlug);
    console.log('📊 Stats:', appState.stats);
    console.log('📅 Agendamentos hoje:', appState.appointments?.length || 0);
    console.log('💼 Serviços:', appState.services?.length || 0);
    console.log('👥 Clientes:', appState.clients?.length || 0);
    console.log('=================');
}