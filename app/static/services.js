import { appState } from './appState.js';
import { API_BASE_URL } from './config.js';
import { servicesCount, servicesList } from './domElements.js';
import { setLoading, showAlert } from './utils.js';

/* =========================================================================
 * ALERTA NO TOPO DA TELA (centralizado, responsivo)
 * -------------------------------------------------------------------------
 * Exibe mensagens no topo centralizado, visível em desktop deitado e mobile.
 * O CSS é injetado uma única vez para não poluir o DOM.
 * ========================================================================= */
function ensureAlertStyles() {
  if (document.getElementById('app-alert-styles')) return;
  const style = document.createElement('style');
  style.id = 'app-alert-styles';
  style.textContent = `
    #app-alert-container {
      position: fixed;
      top: 16px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 9999;
      display: flex;
      flex-direction: column;
      gap: 8px;
      width: min(92vw, 480px);
      pointer-events: none;
    }
    .app-alert {
      pointer-events: auto;
      padding: 12px 16px;
      border-radius: 8px;
      font-size: 14px;
      line-height: 1.4;
      color: #fff;
      box-shadow: 0 6px 18px rgba(0,0,0,.18);
      animation: app-alert-in .2s ease-out;
      word-break: break-word;
    }
    .app-alert--success { background: #16a34a; }
    .app-alert--error   { background: #dc2626; }
    .app-alert--info    { background: #2563eb; }
    .app-alert--warning { background: #d97706; }
    @keyframes app-alert-in {
      from { opacity: 0; transform: translateY(-8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
  `;
  document.head.appendChild(style);
}

function showTopAlert(message, type = 'info', timeout = 4000) {
  ensureAlertStyles();

  let container = document.getElementById('app-alert-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'app-alert-container';
    document.body.appendChild(container);
  }

  const alertEl = document.createElement('div');
  alertEl.className = `app-alert app-alert--${type}`;
  alertEl.textContent = message;
  container.appendChild(alertEl);

  setTimeout(() => {
    alertEl.style.opacity = '0';
    alertEl.style.transition = 'opacity .2s';
    setTimeout(() => alertEl.remove(), 220);
  }, timeout);
}

/* =========================================================================
 * LEITURA SEGURA DE ERROS DA API
 * -------------------------------------------------------------------------
 * Evita o erro "body stream already read": o corpo da Response só pode ser
 * lido UMA vez. Aqui lemos como texto e tentamos converter para JSON.
 * ========================================================================= */
async function extractErrorMessage(response, fallback) {
  const raw = await response.text();
  try {
    const data = JSON.parse(raw);
    return data.detail || data.message || fallback;
  } catch {
    return raw || `${fallback} (status ${response.status})`;
  }
}

/* =========================================================================
 * CARREGAR SERVIÇOS DA EMPRESA
 * -------------------------------------------------------------------------
 * Consome a rota administrativa autenticada por cookie. Atualiza o estado
 * global e re-renderiza a lista.
 * ========================================================================= */
export async function loadServices() {
  setLoading(true);

  try {
    const response = await fetch(`${API_BASE_URL}agendame/services`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      credentials: 'include',
    });

    if (!response.ok) {
      const message = await extractErrorMessage(
        response,
        'Não foi possível carregar os serviços.'
      );
      throw new Error(message);
    }

    const data = await response.json();

    // A API pode retornar array direto ou objeto com "services"
    appState.services = Array.isArray(data) ? data : (data.services || []);

    if (servicesCount) {
      servicesCount.textContent = appState.services.length;
    }

    renderServices(appState.services);

  } catch (error) {
    const message = error.message || 'Erro ao carregar serviços.';
    showTopAlert(message, 'error');

    if (servicesList) {
      servicesList.innerHTML = `
        <div class="empty-state">
          <h3>Não foi possível carregar os serviços</h3>
          <p>${message}</p>
          <button class="btn btn-primary" onclick="window.loadServices()">
            Tentar novamente
          </button>
        </div>
      `;
    }
  } finally {
    setLoading(false);
  }
}

/* =========================================================================
 * RENDERIZAR SERVIÇOS
 * -------------------------------------------------------------------------
 * Aceita diferentes formatos de resposta da API (id/service_id,
 * name/service_name, etc.) para manter compatibilidade com versões antigas.
 * ========================================================================= */
export function renderServices(services) {
  if (!servicesList) return;

  if (!services || services.length === 0) {
    servicesList.innerHTML = `
      <div class="empty-state">
        <h3>Nenhum serviço cadastrado</h3>
        <p>Adicione seu primeiro serviço para começar a receber agendamentos.</p>
        <button class="btn btn-primary" onclick="openNewServiceModal()">
          Adicionar serviço
        </button>
      </div>
    `;
    return;
  }

  servicesList.innerHTML = services.map((service) => {
    // Fallbacks para diferentes formatos de resposta da API
    const serviceId       = service.id || service.service_id || 0;
    const serviceName     = service.name || service.service_name || 'Serviço sem nome';
    const serviceDescription = service.description || '';
    const servicePrice    = parseFloat(service.price || service.service_price || 0);
    const serviceDuration = service.duration_minutes || service.duration || 60;
    const serviceOrder    = service.order || 0;
    const isActive = service.is_active !== undefined
      ? service.is_active
      : (service.active !== undefined ? service.active : true);

    const statusClass = isActive === false ? 'status-inactive' : 'status-active';
    const statusText  = isActive === false ? 'Inativo' : 'Ativo';

    return `
      <div class="service-item" data-service-id="${serviceId}">
        <div class="service-info">
          <div class="service-header">
            <div class="service-name">${serviceName}</div>
            <div class="service-price">R$ ${servicePrice.toFixed(2)}</div>
          </div>
          ${serviceDescription ? `<div class="service-description">${serviceDescription}</div>` : ''}
          <div class="service-details">
            <span class="service-duration">${serviceDuration} min</span>
            <span class="service-order">Ordem: ${serviceOrder}</span>
          </div>
        </div>
        <div class="service-actions">
          <span class="service-status ${statusClass}">${statusText}</span>
          <div class="action-buttons">
            <button class="action-btn action-edit"
                    onclick="editService(${serviceId})"
                    title="Editar serviço">
              Editar
            </button>
            ${isActive === false
              ? `<button class="action-btn action-activate"
                         onclick="activateService(${serviceId})"
                         title="Ativar serviço">Ativar</button>`
              : `<button class="action-btn action-deactivate"
                         onclick="deactivateService(${serviceId})"
                         title="Desativar serviço">Desativar</button>`}
          </div>
        </div>
      </div>
    `;
  }).join('');
}

/* =========================================================================
 * EDIÇÃO DE SERVIÇO
 * -------------------------------------------------------------------------
 * Abre o modal preenchido com os dados atuais do serviço selecionado.
 * ========================================================================= */
export function editService(serviceId) {
  const service = appState.services.find((s) => {
    const id = s.id || s.service_id;
    return id === parseInt(serviceId);
  });

  if (!service) {
    showTopAlert('Serviço não encontrado.', 'error');
    return;
  }

  const serviceName        = service.name || service.service_name || '';
  const serviceDescription = service.description || '';
  const servicePrice       = parseFloat(service.price || service.service_price || 0);
  const serviceDuration    = service.duration_minutes || service.duration || 60;
  const serviceOrder       = service.order || 0;
  const serviceActive = service.is_active !== undefined
    ? service.is_active
    : (service.active !== undefined ? service.active : true);

  document.getElementById('editServiceId').value          = serviceId;
  document.getElementById('editServiceName').value        = serviceName;
  document.getElementById('editServiceDescription').value = serviceDescription;
  document.getElementById('editServicePrice').value       = servicePrice;
  document.getElementById('editServiceDuration').value    = serviceDuration;
  document.getElementById('editServiceOrder').value       = serviceOrder;
  document.getElementById('editServiceActive').checked    = serviceActive;

  const modal = document.getElementById('editServiceModal');
  if (modal) modal.classList.add('show');
}

/* =========================================================================
 * SALVAR SERVIÇO EDITADO
 * -------------------------------------------------------------------------
 * Envia PUT para a rota de atualização. O backend usa o ID do usuário
 * autenticado (cookie) para garantir que o serviço pertence à empresa.
 * ========================================================================= */
export async function saveEditedService() {
  const serviceId       = document.getElementById('editServiceId').value;
  const serviceName     = document.getElementById('editServiceName').value.trim();
  const serviceDescription = document.getElementById('editServiceDescription').value.trim();
  const servicePrice    = parseFloat(document.getElementById('editServicePrice').value);
  const serviceDuration = parseInt(document.getElementById('editServiceDuration').value);
  const serviceOrder    = parseInt(document.getElementById('editServiceOrder').value) || 0;
  const serviceActive   = document.getElementById('editServiceActive').checked;

  if (
    !serviceName ||
    isNaN(servicePrice) || servicePrice <= 0 ||
    isNaN(serviceDuration) || serviceDuration <= 0
  ) {
    showTopAlert('Preencha nome, preço e duração corretamente.', 'error');
    return;
  }

  setLoading(true);

  try {
    const requestData = {
      name: serviceName,
      description: serviceDescription || null,
      price: servicePrice,
      duration_minutes: serviceDuration,
      order: serviceOrder,
      is_active: serviceActive,
    };

    const response = await fetch(
      `${API_BASE_URL}agendame/update/service/${serviceId}`,
      {
        method: 'PUT',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestData),
        credentials: 'include',
      }
    );

    if (!response.ok) {
      const message = await extractErrorMessage(
        response,
        'Não foi possível atualizar o serviço.'
      );
      throw new Error(message);
    }

    const result = await response.json();
    showTopAlert(result.message || 'Serviço atualizado com sucesso.', 'success');

    const modal = document.getElementById('editServiceModal');
    if (modal) modal.classList.remove('show');

    await loadServices();

  } catch (error) {
    showTopAlert(error.message || 'Erro ao atualizar serviço.', 'error');
  } finally {
    setLoading(false);
  }
}

/* =========================================================================
 * NOVO SERVIÇO — ABRIR MODAL
 * -------------------------------------------------------------------------
 * Limpa o formulário e aplica valores padrão (ordem 0, duração 60, ativo).
 * ========================================================================= */
export function openNewServiceModal() {
  const modal = document.getElementById('newServiceModal');
  if (!modal) return;

  const form = document.getElementById('newServiceForm');
  if (form) form.reset();

  document.getElementById('serviceOrder').value    = 0;
  document.getElementById('serviceDuration').value = 60;
  document.getElementById('serviceActive').checked = true;

  modal.classList.add('show');
}

/* =========================================================================
 * SALVAR NOVO SERVIÇO
 * -------------------------------------------------------------------------
 * Envia POST para /agendame/register/service. O vínculo com a empresa é
 * feito no backend via current_user.id (cookie). Não enviamos is_trial
 * porque o backend já resolve isso a partir do usuário autenticado.
 * ========================================================================= */
export async function saveNewService() {
  const serviceName        = document.getElementById('serviceName').value.trim();
  const serviceDescription = document.getElementById('serviceDescription').value.trim();
  const servicePrice       = parseFloat(document.getElementById('servicePrice').value);
  const serviceDuration    = parseInt(document.getElementById('serviceDuration').value);
  const serviceOrder       = parseInt(document.getElementById('serviceOrder').value) || 0;
  const serviceActive      = document.getElementById('serviceActive').checked;

  if (
    !serviceName ||
    isNaN(servicePrice) || servicePrice <= 0 ||
    isNaN(serviceDuration) || serviceDuration <= 0
  ) {
    showTopAlert('Preencha nome, preço e duração corretamente.', 'error');
    return;
  }

  setLoading(true);

  try {
    const requestData = {
      name: serviceName,
      description: serviceDescription || null,
      price: servicePrice,
      duration_minutes: serviceDuration,
      order: serviceOrder,
      is_active: serviceActive,
    };

    const response = await fetch(
      `${API_BASE_URL}agendame/register/service`,
      {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestData),
        credentials: 'include',
      }
    );

    if (!response.ok) {
      const message = await extractErrorMessage(
        response,
        'Não foi possível cadastrar o serviço.'
      );
      throw new Error(message);
    }

    showTopAlert('Serviço cadastrado com sucesso.', 'success');

    const modal = document.getElementById('newServiceModal');
    if (modal) modal.classList.remove('show');

    const form = document.getElementById('newServiceForm');
    if (form) form.reset();

    await loadServices();

  } catch (error) {
    showTopAlert(error.message || 'Erro ao cadastrar serviço.', 'error');
  } finally {
    setLoading(false);
  }
}

/* =========================================================================
 * ATIVAR SERVIÇO
 * -------------------------------------------------------------------------
 * PUT apenas com { is_active: true } — o backend preserva os demais campos.
 * ========================================================================= */
export async function activateService(serviceId) {
  if (!confirm('Deseja ativar este serviço?')) return;

  setLoading(true);

  try {
    const response = await fetch(
      `${API_BASE_URL}agendame/update/service/${serviceId}`,
      {
        method: 'PUT',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({ is_active: true }),
      }
    );

    if (!response.ok) {
      const message = await extractErrorMessage(
        response,
        'Não foi possível ativar o serviço.'
      );
      throw new Error(message);
    }

    const result = await response.json();
    showTopAlert(result.message || 'Serviço ativado com sucesso.', 'success');
    await loadServices();

  } catch (error) {
    showTopAlert(error.message || 'Erro ao ativar serviço.', 'error');
  } finally {
    setLoading(false);
  }
}

/* =========================================================================
 * DESATIVAR OU REMOVER SERVIÇO
 * -------------------------------------------------------------------------
 * OK no confirm -> desativa (soft delete: is_active = false)
 * Cancelar       -> remove definitivamente (DELETE)
 * ========================================================================= */
export async function deactivateService(serviceId) {
  const desativar = confirm(
    'Deseja desativar este serviço?\n\nOK = desativar (pode reativar depois)\nCancelar = remover definitivamente'
  );

  setLoading(true);

  try {
    if (desativar) {
      const response = await fetch(
        `${API_BASE_URL}agendame/update/service/${serviceId}`,
        {
          method: 'PUT',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({ is_active: false }),
        }
      );

      if (!response.ok) {
        const message = await extractErrorMessage(
          response,
          'Não foi possível desativar o serviço.'
        );
        throw new Error(message);
      }

      const result = await response.json();
      showTopAlert(result.message || 'Serviço desativado com sucesso.', 'success');

    } else {
      const deleteResponse = await fetch(
        `${API_BASE_URL}agendame/remove/service/${serviceId}`,
        {
          method: 'DELETE',
          headers: { Accept: 'application/json' },
          credentials: 'include',
        }
      );

      if (!deleteResponse.ok) {
        const message = await extractErrorMessage(
          deleteResponse,
          'Não foi possível remover o serviço.'
        );
        throw new Error(message);
      }

      const result = await deleteResponse.json();
      showTopAlert(result.message || 'Serviço removido com sucesso.', 'success');
    }

    await loadServices();

  } catch (error) {
    showTopAlert(error.message || 'Erro ao processar o serviço.', 'error');
  } finally {
    setLoading(false);
  }
}

/* =========================================================================
 * EXPOSIÇÃO GLOBAL
 * -------------------------------------------------------------------------
 * Necessário porque os botões no HTML usam onclick="..." (escopo global).
 * ========================================================================= */
window.loadServices       = loadServices;
window.renderServices     = renderServices;
window.editService        = editService;
window.saveEditedService  = saveEditedService;
window.openNewServiceModal = openNewServiceModal;
window.saveNewService     = saveNewService;
window.activateService    = activateService;
window.deactivateService  = deactivateService;
