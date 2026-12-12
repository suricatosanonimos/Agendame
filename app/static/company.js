// companyTab.js - Gerenciamento da aba Empresa

import { appState } from './appState.js';
import { setLoading, showAlert } from './utils.js';

// ================================
// ELEMENTOS DOM DA ABA EMPRESA
// ================================
export const companyElements = {
    name: document.getElementById('companyName'),
    type: document.getElementById('companyType'),
    phone: document.getElementById('companyPhone'),
    whatsapp: document.getElementById('companyWhatsApp'),
    slug: document.getElementById('companySlug'),
    url: document.getElementById('companyUrl')
};

// ================================
// API HELPER (HttpOnly)
// ================================
async function apiFetch(url, options = {}) {
    const headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        ...(options.headers || {})
    };

    return fetch(url, {
        ...options,
        headers,
        credentials: 'include'
    });
}

// ================================
// CARREGAR INFORMAÇÕES DA EMPRESA
// ================================
export async function loadCompanyData() {
    console.log('🏢 Carregando dados da empresa...');
    setLoading(true);

    try {
        // 1. Carregar dados do usuário (/auth/me) para pegar o slug
        const userResponse = await apiFetch('/auth/me');
        if (!userResponse.ok) throw new Error('Falha ao carregar dados do usuário');
        
        const userData = await userResponse.json();
        console.log('📋 Dados do /auth/me:', userData);
        
        // 2. Buscar os dados detalhados da empresa (/agendame/slug/info)
        let detailedCompanyData = {};
        if (userData.slug) {
            const companyResponse = await apiFetch(`/agendame/${userData.slug}/info`);
            if (companyResponse.ok) {
                const data = await companyResponse.json();
                detailedCompanyData = data.company || {};
                console.log('🏢 Dados da empresa /info:', detailedCompanyData);
            }
        }

        // 3. Monta o objeto final mapeando os campos corretos
        const finalCompanyData = {
            name: detailedCompanyData.name || userData.business_name || '',
            type: detailedCompanyData.type || '', 
            phone: detailedCompanyData.phone || '',
            whatsapp: detailedCompanyData.whatsapp || '',
            slug: detailedCompanyData.slug || userData.slug || '',
            url: detailedCompanyData.url_default 
                ? `${window.location.origin}${detailedCompanyData.url_default}` 
                : (userData.slug ? `${window.location.origin}/agendame/${userData.slug}` : 'URL não configurada')
        };

        appState.company = finalCompanyData;

        // 4. Preencher os inputs da tela AGORA
        updateCompanyUI();
        updateHeaderInfo(userData);

        console.log('✅ Dados da empresa preenchidos com sucesso.');

    } catch (error) {
        console.error('🚨 Erro ao carregar dados da empresa:', error);
        showAlert('❌ Erro ao carregar dados da empresa', 'error');
    } finally {
        setLoading(false);
    }
}

// ================================
// ATUALIZAR UI DA EMPRESA (INPUTS)
// ================================
function updateCompanyUI() {
    console.log('🎨 Atualizando UI da empresa...');

    const { name, type, phone, whatsapp, slug, url } = companyElements;
    const company = appState.company || {};

    // Preenche os inputs com os dados da empresa
    if (name) name.value = company.name || '';
    if (type) type.value = company.type || '';
    if (phone) phone.value = company.phone || '';
    if (whatsapp) whatsapp.value = company.whatsapp || '';
    if (slug) slug.value = company.slug || '';

    if (url) {
        if (company.url && company.url !== 'URL não configurada') {
            url.textContent = company.url;
            url.href = company.url;
            url.style.cursor = 'pointer';
            url.title = 'Clique para visitar';
        } else {
            url.textContent = 'URL não configurada';
            url.href = '#';
            url.style.cursor = 'default';
            url.title = '';
        }
    }

    console.log('✅ UI da empresa atualizada');
}

// ================================
// ATUALIZAR INFORMAÇÕES DO HEADER
// ================================
function updateHeaderInfo(userData) {
    const userName = document.getElementById('userName');
    const userBusiness = document.getElementById('userBusiness');
    const userGreeting = document.getElementById('userGreeting');
    const userCompanyType = document.getElementById('companyType');

    if (userName) {
        userName.textContent = userData.username || userData.email || 'Usuário';
    }

    if (userBusiness) {
        userBusiness.textContent = userData.business_name || 'Minha Empresa';
    }

    if (userGreeting) {
        const displayName = userData.username || userData.email?.split('@')[0] || 'Usuário';
        userGreeting.textContent = displayName;
    }

    if (userCompanyType) {
        userCompanyType.textContent = userData.business_type || userData.slug || 'N/A';
    }
}

// ================================
// SALVAR INFORMAÇÕES DA EMPRESA
// ================================
export async function saveCompanyData() {
    console.log('💾 Salvando dados da empresa...');
    setLoading(true);

    try {
        const { name, type, phone, whatsapp } = companyElements;

        if (!name?.value?.trim()) {
            throw new Error('O nome da empresa é obrigatório');
        }

        const payload = {
            business_name: name.value.trim(),
            business_type: type?.value?.trim() || '',
            phone: phone?.value?.trim() || '',
            whatsapp: whatsapp?.value?.trim() || phone?.value?.trim() || ''
        };

        console.log('📤 Enviando payload:', payload);

        const response = await apiFetch('/auth/update', {
            method: 'PUT',
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Falha na API: ${response.status} - ${errorText}`);
        }

        const result = await response.json();
        console.log('📥 Resposta da API:', result);

        if (result.user) {
            // Atualiza o appState
            appState.user = { ...appState.user, ...result.user };
            appState.company = {
                name: result.user.business_name || '',
                type: result.user.business_type || '',
                phone: result.user.phone || '',
                whatsapp: result.user.whatsapp || '',
                slug: result.user.business_slug || appState.company?.slug || '',
                url: (result.user.business_slug || appState.company?.slug) ? 
                    `${window.location.origin}/agendame/${result.user.business_slug || appState.company.slug}` : 
                    'URL não configurada'
            };

            // Atualiza o localStorage
            localStorage.setItem('agendame_user', JSON.stringify({
                ...JSON.parse(localStorage.getItem('agendame_user') || '{}'),
                ...result.user
            }));
            localStorage.setItem('agendame_company', JSON.stringify(appState.company));

            // Atualiza a interface
            updateCompanyUI();
            updateHeaderInfo(result.user);

            showAlert('✅ Dados da empresa salvos com sucesso!', 'success');

            // Atualiza o dashboard
            if (window.refreshData) {
                window.refreshData();
            }
        } else {
            throw new Error('Resposta inesperada da API');
        }

    } catch (error) {
        console.error('🚨 Erro ao salvar empresa:', error);
        showAlert(`❌ ${error.message}`, 'error');
    } finally {
        setLoading(false);
    }
}

// ================================
// COPIAR URL DA EMPRESA
// ================================
export function copyCompanyURL() {
    console.log('📋 Copiando URL da empresa...');

    const { url } = companyElements;
    const company = appState.company || {};

    let urlToCopy = '';

    if (url && url.textContent && url.textContent !== 'URL não configurada') {
        urlToCopy = url.textContent;
    } else if (company.url && company.url !== 'URL não configurada') {
        urlToCopy = company.url;
    } else if (company.slug) {
        urlToCopy = `${window.location.origin}/agendame/${company.slug}`;
    }

    if (!urlToCopy) {
        showAlert('⚠️ URL não disponível para copiar', 'warning');
        return;
    }

    navigator.clipboard.writeText(urlToCopy).then(() => {
        showAlert('✅ URL copiada para a área de transferência!', 'success');

        const copyBtn = document.querySelector('#companyTab .btn-outline');
        if (copyBtn) {
            const originalText = copyBtn.innerHTML;
            copyBtn.innerHTML = '<i class="fas fa-check"></i> Copiado!';
            copyBtn.style.background = '#10b981';
            copyBtn.style.color = 'white';

            setTimeout(() => {
                copyBtn.innerHTML = originalText;
                copyBtn.style.background = '';
                copyBtn.style.color = '';
            }, 2000);
        }
    }).catch(err => {
        console.error('🚨 Erro ao copiar URL:', err);
        showAlert('❌ Erro ao copiar URL', 'error');
    });
}

// ================================
// INICIALIZAR ABA EMPRESA
// ================================
export function initCompanyTab() {
    console.log('🏢 Inicializando aba Empresa...');

    // Se os elementos não existirem, não faz nada
    if (!companyElements.name) {
        console.warn('⚠️ Elementos da aba empresa não encontrados no DOM.');
        return;
    }

    // Configura o botão de salvar
    const saveButton = document.querySelector('#companyTab .form-actions .btn-primary');
    if (saveButton) {
        // Remove listeners antigos para não duplicar
        saveButton.removeEventListener('click', saveCompanyData);
        saveButton.addEventListener('click', saveCompanyData);
    }

    // Configura o botão de copiar
    const copyButton = document.querySelector('#companyTab .btn-outline');
    if (copyButton) {
        copyButton.removeEventListener('click', copyCompanyURL);
        copyButton.addEventListener('click', copyCompanyURL);
    }

    // Efeito de "edição" nos inputs
    const { name, type, phone, whatsapp } = companyElements;
    [name, type, phone, whatsapp].forEach(input => {
        if (input) {
            input.addEventListener('input', function() {
                const saveBtn = document.querySelector('#companyTab .form-actions .btn-primary');
                if (saveBtn) {
                    saveBtn.innerHTML = '<i class="fas fa-save"></i> Salvar Alterações';
                }
            });
        }
    });

    console.log('✅ Aba Empresa inicializada');
}

// ================================
// EXPORTAR PARA ESCOPO GLOBAL
// ================================
window.loadCompanyData = loadCompanyData;
window.saveCompanyInfo = saveCompanyData;
window.copyCompanyUrl = copyCompanyURL;