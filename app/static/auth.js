// auth.js - Gerenciamento de autenticação

let currentUser = null;
let authToken = null; // Mantido apenas para compatibilidade de interface

const IS_PRODUCTION = window.location.protocol === 'https:' || window.location.hostname !== 'localhost';
const API_BASE_URL = window.location.origin + '/';

/**
 * Inicializa o sistema de autenticação
 */
window.initAuth = function() {
    console.log('🔐 Inicializando sistema de autenticação...');
    console.log(`🌍 Ambiente: ${IS_PRODUCTION ? 'Produção' : 'Desenvolvimento'}`);
    console.log(`🌐 API Base: ${API_BASE_URL}`);

    const storedUser = localStorage.getItem('agendame_user');
    if (storedUser) {
        console.log('📝 Dados locais encontrados, verificando validade com o servidor...');
        return validateTokenAndLoadUser();
    }

    console.log('📭 Nenhum dado local encontrado, usuário não autenticado');
    return Promise.resolve(false);
};

/**
 * Realiza login do usuário
 */
window.loginUser = async function(email, password) {
    console.log('🔐 Tentando login para:', email);

    try {
        showLoading(true);

        const formData = new URLSearchParams();
        formData.append('username', email);
        formData.append('password', password);

        const response = await fetch(`${API_BASE_URL}auth/login`, {
            method: 'POST',
            body: formData,
            headers: {
                'Accept': 'application/json',
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            credentials: 'include', // CRÍTICO: Permite receber e enviar o cookie HttpOnly
        });

        console.log('📥 Resposta recebida:', response.status, response.statusText);

        if (!response.ok) {
            let errorMessage = 'Credenciais inválidas';
            try {
                const text = await response.text();
                if (text) {
                    const errorData = JSON.parse(text);
                    errorMessage = errorData.detail || errorData.message || errorMessage;
                }
            } catch (e) {
                if (response.status === 401) errorMessage = 'E-mail ou senha incorretos';
                else if (response.status === 403) errorMessage = 'Conta desativada ou sem acesso';
                else if (response.status === 404) errorMessage = 'Endpoint não encontrado.';
                else if (response.status >= 500) errorMessage = 'Erro interno do servidor.';
            }
            throw new Error(errorMessage);
        }

        const data = await response.json();
        console.log('✅ Dados recebidos do login:', data);

        if (data.access_token) {
            authToken = data.access_token;
        }

        // Montar objeto do usuário de forma consistente
        currentUser = {
            id: data.user_id, // Login retorna user_id
            email: data.email,
            username: data.username || data.email.split('@')[0],
            business_name: data.business_name || 'Minha Empresa',
            is_trial: data.is_trial || false,
            slug: data.slug || '',
            days_remaining: data.days_remaining !== undefined ? data.days_remaining : 0
        };

        // Persistir dados do usuário
        localStorage.setItem('agendame_user', JSON.stringify(currentUser));
        localStorage.setItem('user_id', currentUser.id);
        localStorage.setItem('is_trial', currentUser.is_trial ? '1' : '0');
        localStorage.setItem('days_remaining', String(currentUser.days_remaining));

        // Tentar carregar dados completos (se houver mais campos no /me)
        try {
            await loadUserData();
        } catch (loadError) {
            console.warn('⚠️ Usando dados básicos do login pois /me falhou:', loadError);
        }

        showMessage('Login realizado com sucesso!', 'success');
        redirectAfterLogin();
        return true;

    } catch (error) {
        console.error('🚨 Erro completo no login:', error);
        let userMessage = error.message;
        if (error.message.includes('NetworkError') || error.message.includes('Failed to fetch')) {
            userMessage = 'Erro de conexão. Verifique sua internet e tente novamente.';
        }
        showMessage(userMessage, 'error');
        return false;
    } finally {
        showLoading(false);
    }
};

/**
 * Carrega dados COMPLETOS do usuário atual
 */
async function loadUserData() {
    try {
        console.log('👤 Carregando dados completos do usuário via /auth/me...');

        const response = await fetch(`${API_BASE_URL}auth/me`, {
            headers: { 'Accept': 'application/json' },
            credentials: 'include', 
        });

        if (response.ok) {
            const userData = await response.json();
            console.log('✅ Dados do /auth/me carregados');

            // A rota /me retorna 'id', mas o login retorna 'user_id'.
            // Normalizamos para garantir consistência no objeto final.
            if (userData.id && !userData.user_id) {
                userData.user_id = userData.id;
            }

            // Mesclar com os dados existentes
            currentUser = { 
                ...currentUser, 
                ...userData,
                id: userData.id || userData.user_id
            };

            // Atualizar localStorage
            localStorage.setItem('agendame_user', JSON.stringify(currentUser));
            localStorage.setItem('is_trial', currentUser.is_trial ? '1' : '0');
            if (currentUser.days_remaining !== undefined) {
                localStorage.setItem('days_remaining', String(currentUser.days_remaining));
            }

            // ATUALIZA O MODAL DE TRIAL (Integração com show_modal_trial.js)
            if (typeof window.updateTrialData === 'function') {
                window.updateTrialData({
                    is_trial: currentUser.is_trial,
                    days_remaining: currentUser.days_remaining
                });
            }

            updateUserInterface();
            return currentUser;
        } else {
            console.warn('⚠️ /auth/me falhou:', response.status);
            if (response.status === 401) {
                clearAuth();
                throw new Error('Sessão expirada');
            }
            throw new Error('Não foi possível carregar dados do usuário');
        }
    } catch (error) {
        console.error('🚨 Erro ao carregar dados do usuário:', error);
        throw error;
    }
}

/**
 * Atualiza a interface com dados do usuário
 */
function updateUserInterface() {
    try {
        if (!currentUser) return;

        const userNameElement = document.getElementById('userName');
        if (userNameElement) userNameElement.textContent = currentUser.username || currentUser.email || 'Usuário';

        const userBusinessElement = document.getElementById('userBusiness');
        if (userBusinessElement) userBusinessElement.textContent = currentUser.business_name || 'Agendame';

        const userGreetingElement = document.getElementById('userGreeting');
        if (userGreetingElement) userGreetingElement.textContent = currentUser.username || 'Usuário';

        // Lógica do Banner Trial
        const trialBanner = document.getElementById('trialBanner');
        if (trialBanner) {
            const isTrial = currentUser.is_trial || localStorage.getItem('is_trial') === '1';
            trialBanner.style.display = isTrial ? 'block' : 'none';

            if (isTrial) {
                const trialDaysElement = document.getElementById('trialDays');
                if (trialDaysElement) {
                    const days = currentUser.days_remaining !== undefined ? currentUser.days_remaining : localStorage.getItem('days_remaining') || 0;
                    trialDaysElement.textContent = `${days} dias restantes`;
                }
            }
        }

        console.log('✅ Interface atualizada');
    } catch (error) {
        console.error('Erro ao atualizar interface:', error);
    }
}

/**
 * Valida o token e carrega usuário
 */
async function validateTokenAndLoadUser() {
    try {
        console.log('🔍 Validando sessão via /auth/me...');

        const response = await fetch(`${API_BASE_URL}auth/me`, {
            headers: { 'Accept': 'application/json' },
            credentials: 'include',
        });

        if (response.ok) {
            const userData = await response.json();
            
            // Normaliza ID
            if (userData.id && !userData.user_id) {
                userData.user_id = userData.id;
            }

            const storedUser = localStorage.getItem('agendame_user');
            const localData = storedUser ? JSON.parse(storedUser) : {};
            
            currentUser = { 
                ...localData, 
                ...userData,
                id: userData.id || userData.user_id
            };

            localStorage.setItem('agendame_user', JSON.stringify(currentUser));
            localStorage.setItem('is_trial', currentUser.is_trial ? '1' : '0');
            if (currentUser.days_remaining !== undefined) {
                localStorage.setItem('days_remaining', String(currentUser.days_remaining));
            }

            // ATUALIZA O MODAL DE TRIAL (Integração com show_modal_trial.js)
            if (typeof window.updateTrialData === 'function') {
                window.updateTrialData({
                    is_trial: currentUser.is_trial,
                    days_remaining: currentUser.days_remaining
                });
            }

            updateUserInterface();
            return true;
        } else if (response.status === 401) {
            console.warn('⚠️ Sessão expirada (401)');
            clearAuth();
            return false;
        } else {
            console.warn('⚠️ Erro ao validar sessão:', response.status);
            const storedUser = localStorage.getItem('agendame_user');
            if (storedUser) {
                currentUser = JSON.parse(storedUser);
                updateUserInterface();
                return true;
            }
            clearAuth();
            return false;
        }
    } catch (error) {
        console.error('🚨 Erro ao validar sessão:', error);
        return false;
    }
}

/**
 * Realiza logout
 */
window.logoutUser = function() {
    console.log('🚪 Realizando logout...');
    showLogoutLoading(true);

    fetch(`${API_BASE_URL}auth/logout`, {
        method: 'GET',
        credentials: 'include'
    })
    .then(response => {
        clearAuth();
        setTimeout(() => {
            window.location.href = '/login?success=Logout realizado com sucesso';
        }, 500);
    })
    .catch(error => {
        console.error('Erro no logout:', error);
        clearAuth();
        window.location.href = '/login?error=Erro durante logout';
    })
    .finally(() => {
        showLogoutLoading(false);
    });
};

/**
 * Mostra loading durante logout
 */
function showLogoutLoading(show) {
    const logoutBtn = document.querySelector('[onclick*="logout"], [onclick*="Logout"]');
    if (logoutBtn) {
        logoutBtn.disabled = show;
        logoutBtn.innerHTML = show
            ? '<i class="fas fa-spinner fa-spin"></i> Saindo...'
            : '<i class="fas fa-sign-out-alt"></i> Sair';
    }
}

/**
 * Limpa todos os dados de autenticação
 */
function clearAuth() {
    console.log('🧹 Limpando dados de autenticação...');

    const itemsToRemove = [
        'agendame_token',
        'agendame_user',
        'agendame_company',
        'agendame_slug',
        'business_name',
        'is_trial',
        'user_data',
        'auth_token',
        'refresh_token',
        'user_id',
        'days_remaining'
    ];

    itemsToRemove.forEach(item => localStorage.removeItem(item));
    sessionStorage.clear();

    currentUser = null;
    authToken = null;
    console.log('✅ Dados de autenticação limpos');
}

window.isAuthenticated = function() {
    return !!currentUser || !!localStorage.getItem('agendame_user');
};

window.getUser = function() { return currentUser; };
window.getToken = function() { return authToken; };

/**
 * Redireciona após login bem-sucedido
 */
function redirectAfterLogin() {
    const urlParams = new URLSearchParams(window.location.search);
    const nextUrl = urlParams.get('next') || '/agendame/dashboard';

    setTimeout(() => {
        window.location.href = nextUrl;
    }, 1500);
}

/**
 * Mostra mensagem na interface
 */
function showMessage(message, type = 'info') {
    console.log(`📢 ${type}: ${message}`);
    const alertContainer = document.getElementById('alertContainer');

    if (!alertContainer) {
        if (type === 'error') alert(`Erro: ${message}`);
        else if (type === 'success') alert(`Sucesso: ${message}`);
        else alert(message);
        return;
    }

    const existingAlerts = alertContainer.querySelectorAll(`.alert-${type}`);
    existingAlerts.forEach(alert => alert.remove());

    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type}`;
    alertDiv.innerHTML = `
        <div class="alert-content">
            <i class="fas fa-${getIconForType(type)}"></i>
            <span>${message}</span>
            <button onclick="this.parentElement.parentElement.remove()" class="alert-close">
                <i class="fas fa-times"></i>
            </button>
        </div>
    `;

    alertContainer.appendChild(alertDiv);

    setTimeout(() => {
        if (alertDiv.parentElement === alertContainer) alertDiv.remove();
    }, 5000);
}

function getIconForType(type) {
    switch(type) {
        case 'success': return 'check-circle';
        case 'error': return 'exclamation-circle';
        case 'warning': return 'exclamation-triangle';
        default: return 'info-circle';
    }
}

/**
 * Mostra/oculta loading
 */
function showLoading(show) {
    const loadingOverlay = document.getElementById('loadingOverlay');
    const loginBtn = document.getElementById('loginBtn');

    if (loadingOverlay) loadingOverlay.style.display = show ? 'flex' : 'none';
    if (loginBtn) {
        loginBtn.disabled = show;
        loginBtn.innerHTML = show
            ? '<i class="fas fa-spinner fa-spin"></i> Autenticando...'
            : '<i class="fas fa-sign-in-alt"></i> Entrar na Conta';
    }
}

/**
 * Protege rotas que requerem autenticação
 */
window.protectRoute = function() {
    if (!isAuthenticated() && !window.location.pathname.includes('/login')) {
        const currentPath = window.location.pathname + window.location.search;
        window.location.href = `/login?next=${encodeURIComponent(currentPath)}`;
        return false;
    }

    if (isAuthenticated() && window.location.pathname.includes('/login')) {
        window.location.href = '/agendame/dashboard';
        return false;
    }
    return true;
};

/**
 * Inicializa formulário de login
 */
window.initLoginForm = function() {
    const loginForm = document.getElementById('loginForm');
    if (!loginForm) return;

    loginForm.addEventListener('submit', async function(e) {
        e.preventDefault();
        const email = document.getElementById('email').value.trim();
        const password = document.getElementById('password').value;

        if (!email || !password) {
            showMessage('Por favor, preencha todos os campos', 'warning');
            return;
        }

        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!emailRegex.test(email)) {
            showMessage('Por favor, insira um email válido', 'warning');
            return;
        }
        await loginUser(email, password);
    });

    const urlParams = new URLSearchParams(window.location.search);
    const trialEmail = urlParams.get('email');
    const error = urlParams.get('error');
    const success = urlParams.get('success');

    if (trialEmail) {
        document.getElementById('email').value = trialEmail;
        showMessage('✨ Conta trial criada com sucesso! Faça login para acessar.', 'success');
    }

    if (error) showMessage(decodeURIComponent(error), 'error');
    if (success) showMessage(decodeURIComponent(success), 'success');
};

window.initLogoutButton = function() {
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            if (confirm('Tem certeza que deseja sair?')) logoutUser();
        });
    }

    document.querySelectorAll('.logout-btn').forEach(btn => {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            if (confirm('Tem certeza que deseja sair?')) logoutUser();
        });
    });
};

window.initPasswordToggle = function() {
    const toggleBtn = document.querySelector('.toggle-password');
    if (toggleBtn) {
        toggleBtn.addEventListener('click', function() {
            const passwordInput = document.getElementById('password');
            const icon = this.querySelector('i');
            if (passwordInput.type === 'password') {
                passwordInput.type = 'text';
                icon.className = 'fas fa-eye-slash';
            } else {
                passwordInput.type = 'password';
                icon.className = 'fas fa-eye';
            }
        });
    }
};

window.testConnection = async function() {
    try {
        const response = await fetch(`${API_BASE_URL}health`, {
            method: 'GET',
            headers: { 'Accept': 'application/json' }
        });
        return response.ok;
    } catch (error) {
        return false;
    }
};

// Inicializar quando o DOM carregar
document.addEventListener('DOMContentLoaded', function() {
    testConnection().then(isConnected => {
        if (!isConnected) showMessage('Problemas de conexão com o servidor.', 'warning');
    });

    if (window.location.pathname.includes('/login')) {
        initLoginForm();
        initPasswordToggle();
    }

    initLogoutButton();

    if (window.location.pathname.includes('/agendame/')) {
        initAuth().then(isValid => {
            if (!isValid) protectRoute();
        }).catch(error => {
            console.error('❌ Erro na inicialização:', error);
            protectRoute();
        });
    }
});

window.AgendameAuth = {
    login: loginUser,
    logout: logoutUser,
    isAuthenticated: isAuthenticated,
    getUser: getUser,
    getToken: getToken,
    protectRoute: protectRoute,
    testConnection: testConnection
};