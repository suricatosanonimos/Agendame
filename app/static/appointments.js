// appointments.js - Gerenciamento de agendamentos
// Sincronizado com as rotas do back-end (/agendame/appointments/...)

import { appState } from './appState.js';
import { API_BASE_URL } from './config.js';
import {
    allAppointmentsCount,
    allAppointmentsList,
    appointmentClientName,
    appointmentClientPhone,
    appointmentDate,
    appointmentDateFilter,
    appointmentNotes,
    appointmentService,
    appointmentTime,
    newAppointmentModal,
    nextAppointmentsList,
    todayAppointmentsEl
} from './domElements.js';
import { closeModal, setLoading, showAlert } from './utils.js';

// ============================================================================
// Constantes e estado
// ============================================================================

const PAGE_SIZE = 20;
const ACTIVE_STATUSES = ['scheduled', 'confirmed'];
const ENABLE_AUTO_TOOLBAR = true;

const statusMap = {
    'scheduled': { text: 'Agendado', class: 'status-scheduled' },
    'confirmed': { text: 'Confirmado', class: 'status-confirmed' },
    'completed': { text: 'Concluído', class: 'status-completed' },
    'cancelled': { text: 'Cancelado', class: 'status-cancelled' },
    'no_show': { text: 'Não Compareceu', class: 'status-no-show' }
};

const statusActions = {
    scheduled: [
        { status: 'confirmed', label: 'Confirmar', icon: 'fa-check', iconClass: 'btn-confirm' },
        { status: 'cancelled', label: 'Cancelar', icon: 'fa-ban', iconClass: 'btn-cancel' }
    ],
    confirmed: [
        { status: 'completed', label: 'Concluir', icon: 'fa-check-double', iconClass: 'btn-complete' },
        { status: 'no_show', label: 'Não compareceu', icon: 'fa-user-slash', iconClass: 'btn-noshow' },
        { status: 'cancelled', label: 'Cancelar', icon: 'fa-ban', iconClass: 'btn-cancel' }
    ],
    completed: [],
    cancelled: [
        { status: 'scheduled', label: 'Reabrir', icon: 'fa-undo', iconClass: 'btn-reopen' }
    ],
    no_show: [
        { status: 'scheduled', label: 'Reabrir', icon: 'fa-undo', iconClass: 'btn-reopen' }
    ]
};

let currentFilters = {};
const appointmentsCache = new Map();
let appointmentsToolbar = null;
let appointmentsPagination = null;
let toolbarSearchTimer = null;
let newAppointmentListenersBound = false;
let newAppointmentAvailableTimes = null;
let isSavingAppointment = false;
let availableTimesRequestId = 0;
let modalKeyHandler = null;

// ============================================================================
// Funções auxiliares
// ============================================================================

function escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function toDateInputValue(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

function getTodayString() {
    return toDateInputValue(new Date());
}

function getDateOffsetString(days) {
    const date = new Date();
    date.setDate(date.getDate() + days);
    return toDateInputValue(date);
}

function parseLocalDate(dateString) {
    if (!dateString) return null;
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(dateString));
    if (match) {
        return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
    }
    const parsed = new Date(dateString);
    return isNaN(parsed.getTime()) ? null : parsed;
}

function normalizeDateOnly(value) {
    if (!value) return '';
    const match = /^(\d{4}-\d{2}-\d{2})/.exec(String(value));
    if (match) return match[1];
    const parsed = new Date(value);
    return isNaN(parsed.getTime()) ? '' : toDateInputValue(parsed);
}

function formatDate(dateString) {
    if (!dateString) return '';
    const date = parseLocalDate(dateString);
    return date ? date.toLocaleDateString('pt-BR') : dateString;
}

function formatTime(timeString) {
    if (!timeString) return '';
    try {
        if (timeString.includes(':')) return timeString.substring(0, 5);
        return timeString;
    } catch (e) {
        return timeString;
    }
}

function formatPhone(phone) {
    if (!phone) return 'Não informado';
    const cleaned = phone.toString().replace(/\D/g, '');
    if (cleaned.length === 11) {
        return `(${cleaned.substring(0, 2)}) ${cleaned.substring(2, 7)}-${cleaned.substring(7)}`;
    } else if (cleaned.length === 10) {
        return `(${cleaned.substring(0, 2)}) ${cleaned.substring(2, 6)}-${cleaned.substring(6)}`;
    }
    return phone;
}

function formatCurrency(value) {
    return (Number(value) || 0).toLocaleString('pt-BR', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function extractAppointmentData(app) {
    const status = app.status || 'scheduled';
    const servicePrice = parseFloat(app.service?.price || app.price || 0) || 0;
    const appointmentDateValue = app.date || app.appointment_date || '';
    const appointmentTimeValue = app.time || app.appointment_time || '';
    const clientPhone = (app.client?.phone || app.client_phone || '').toString();
    const createdAt = app.created_at || '';

    return {
        appId: app.id || 0,
        status,
        statusInfo: statusMap[status] || statusMap.scheduled,
        clientName: app.client?.name || app.client_name || 'Cliente não informado',
        clientPhone,
        clientId: app.client?.client_id || app.client_id || null,
        serviceName: app.service?.name || app.service_name || 'Serviço não informado',
        serviceId: app.service?.id || app.service_id || null,
        servicePrice,
        appointmentDate: appointmentDateValue,
        appointmentTime: appointmentTimeValue,
        notes: app.notes || '',
        createdAt,
        formattedDate: formatDate(appointmentDateValue),
        formattedTime: formatTime(appointmentTimeValue),
        formattedPrice: formatCurrency(servicePrice),
        formattedPhone: formatPhone(clientPhone),
        formattedCreatedAt: createdAt ? new Date(createdAt).toLocaleString('pt-BR') : ''
    };
}

// ============================================================================
// Comunicação com a API (usa cookie HttpOnly, sem Bearer token)
// ============================================================================

async function extractErrorMessage(response, fallback) {
    try {
        const data = await response.json();
        if (typeof data.detail === 'string') return data.detail;
        if (Array.isArray(data.detail)) {
            return data.detail.map(item => item.msg).filter(Boolean).join('; ') || fallback;
        }
    } catch (e) {}
    return fallback || `Erro ${response.status}: ${response.statusText}`;
}

async function apiFetch(path, { method = 'GET', query = null, body = undefined, errorMessage = 'Erro na requisição' } = {}) {
    const params = new URLSearchParams();
    if (query) {
        Object.entries(query).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.append(key, value);
            }
        });
    }
    const queryString = params.toString();
    const url = `${API_BASE_URL}${path}${queryString ? `?${queryString}` : ''}`;

    const hasBody = body !== undefined;
    const response = await fetch(url, {
        method,
        headers: {
            'Accept': 'application/json',
            ...(hasBody ? { 'Content-Type': 'application/json' } : {})
        },
        credentials: 'include', // Envia o cookie HttpOnly
        body: hasBody ? JSON.stringify(body) : undefined
    });

    if (!response.ok) {
        throw new Error(await extractErrorMessage(response, errorMessage));
    }
    return response.json();
}

async function fetchServices() {
    try {
        const data = await apiFetch('company/services', {
            errorMessage: 'Erro ao carregar serviços'
        });
        return data.services || [];
    } catch (error) {
        console.error('Erro ao carregar serviços:', error);
        return [];
    }
}

// ============================================================================
// Estilos dos elementos criados por este arquivo
// ============================================================================

function ensureAppointmentStyles() {
    if (document.getElementById('appointments-dynamic-styles')) return;

    const style = document.createElement('style');
    style.id = 'appointments-dynamic-styles';
    style.textContent = `
        .apt-toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; }
        .apt-toolbar-field { padding: 8px 10px; border: 1px solid #d0d5dd; border-radius: 8px; min-width: 140px; font: inherit; }
        .apt-pagination { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: center; margin-top: 16px; }
        .apt-pagination-info { font-size: 0.9rem; opacity: 0.8; }
        .apt-available-times { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
        .apt-time-chip { padding: 6px 12px; border: 1px solid #d0d5dd; border-radius: 999px; background: transparent; color: inherit; cursor: pointer; font: inherit; }
        .apt-time-chip:hover { border-color: currentColor; }
        .apt-time-chip.selected { background: #4f46e5; border-color: #4f46e5; color: #fff; }
        .apt-hint { margin: 0; font-size: 0.85rem; opacity: 0.75; }
        .apt-hint-error { color: #b42318; opacity: 1; }
        .apt-modal-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
        .btn-icon.btn-confirm { color: #1a7f37; }
        .btn-icon.btn-complete { color: #0b6bcb; }
        .btn-icon.btn-noshow { color: #b54708; }
        .btn-icon.btn-cancel, .btn-icon.btn-delete { color: #b42318; }
        .btn-icon.btn-reopen { color: #667085; }
    `;
    document.head.appendChild(style);
}

// ============================================================================
// Cache e busca de agendamentos
// ============================================================================

function cacheAppointments(list) {
    (list || []).forEach(app => {
        if (app && app.id !== undefined && app.id !== null) {
            appointmentsCache.set(Number(app.id), app);
        }
    });
}

export function getAppointmentById(appointmentId) {
    const id = parseInt(appointmentId);
    const fromState = (appState.appointments || []).find(app => app.id === id);
    return fromState || appointmentsCache.get(id) || null;
}

async function fetchAppointmentById(appointmentId) {
    try {
        const appointment = await apiFetch(`agendame/appointments/${appointmentId}`, {
            errorMessage: 'Agendamento não encontrado'
        });
        cacheAppointments([appointment]);
        return appointment;
    } catch (error) {
        console.error('Erro ao buscar agendamento:', error);
        return null;
    }
}

async function resolveAppointment(appointmentId) {
    return getAppointmentById(appointmentId) || await fetchAppointmentById(appointmentId);
}

// ============================================================================
// Renderização
// ============================================================================

function buildStatusButtons(appId, status, withLabel = false) {
    return (statusActions[status] || []).map((action, index) => {
        const onclick = `changeAppointmentStatus(${appId}, '${action.status}')`;

        if (withLabel) {
            const btnClass = index === 0 ? 'btn-primary' : 'btn-secondary';
            return `
                <button type="button" class="btn btn-sm ${btnClass}" onclick="${onclick}">
                    <i class="fas ${action.icon}"></i> ${action.label}
                </button>`;
        }

        return `
            <button class="btn-icon ${action.iconClass}" onclick="${onclick}" title="${action.label}">
                <i class="fas ${action.icon}"></i>
            </button>`;
    }).join('');
}

export function renderAppointments(appointments, container, isCompact = false) {
    if (!container) return;

    if (!appointments || appointments.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <i class="fas fa-calendar-times"></i>
                <h3>Nenhum agendamento encontrado</h3>
                <p>${isCompact ? 'Não há agendamentos próximos' : 'Não há agendamentos para o período selecionado'}</p>
            </div>
        `;
        return;
    }

    cacheAppointments(appointments);

    container.innerHTML = appointments.map(app => {
        const d = extractAppointmentData(app);
        const clientName = escapeHtml(d.clientName);
        const serviceName = escapeHtml(d.serviceName);

        const whatsappButton = d.clientPhone ? `
            <button class="${isCompact ? 'btn btn-sm' : 'btn-icon'} btn-whatsapp"
                onclick="sendWhatsAppReminderById(${d.appId})"
                title="Enviar lembrete por WhatsApp">
                <i class="fab fa-whatsapp"></i>
            </button>
        ` : '';

        if (isCompact) {
            return `
                <div class="appointment-item" data-appointment-id="${d.appId}">
                    <div class="appointment-info">
                        <div class="appointment-client">${clientName}</div>
                        <div class="appointment-service">${serviceName}</div>
                        <div class="appointment-details">
                            <span class="appointment-date"><i class="far fa-calendar"></i> ${d.formattedDate}</span>
                            <span class="appointment-time"><i class="far fa-clock"></i> ${d.formattedTime}</span>
                            <span class="appointment-price"><i class="fas fa-money-bill-wave"></i> R$ ${d.formattedPrice}</span>
                        </div>
                    </div>
                    <div class="appointment-actions">
                        <span class="appointment-status ${d.statusInfo.class}">${d.statusInfo.text}</span>
                        ${whatsappButton}
                        <button class="btn btn-sm btn-view"
                            onclick="viewAppointmentDetails(${d.appId})"
                            title="Ver detalhes">
                            <i class="fas fa-eye"></i>
                        </button>
                    </div>
                </div>
            `;
        }

        return `
            <div class="appointment-row" data-appointment-id="${d.appId}">
                <div class="appointment-column">
                    <div class="appointment-client-name">${clientName}</div>
                    <div class="appointment-client-phone">${d.formattedPhone}</div>
                </div>
                <div class="appointment-column">
                    <div class="appointment-service-name">${serviceName}</div>
                    <div class="appointment-service-price">R$ ${d.formattedPrice}</div>
                </div>
                <div class="appointment-column">
                    <div class="appointment-date-time">${d.formattedDate} às ${d.formattedTime}</div>
                    ${d.notes ? `<div class="appointment-notes">${escapeHtml(d.notes)}</div>` : ''}
                </div>
                <div class="appointment-column">
                    <span class="appointment-status-badge ${d.statusInfo.class}">${d.statusInfo.text}</span>
                </div>
                <div class="appointment-column appointment-actions-column">
                    ${whatsappButton}
                    <button class="btn-icon btn-view"
                        onclick="viewAppointmentDetails(${d.appId})"
                        title="Ver detalhes">
                        <i class="fas fa-eye"></i>
                    </button>
                    <button class="btn-icon btn-edit"
                        onclick="editAppointment(${d.appId})"
                        title="Editar agendamento">
                        <i class="fas fa-edit"></i>
                    </button>
                    ${buildStatusButtons(d.appId, d.status)}
                    <button class="btn-icon btn-delete"
                        onclick="deleteAppointment(${d.appId})"
                        title="Excluir agendamento">
                        <i class="fas fa-trash"></i>
                    </button>
                </div>
            </div>
        `;
    }).join('');
}

// ============================================================================
// Barra de filtros e paginação
// ============================================================================

function applyFilterPatch(patch) {
    const next = { ...currentFilters, ...patch, offset: 0 };
    Object.keys(next).forEach(key => {
        if (next[key] === '' || next[key] === null || next[key] === undefined || next[key] === 'all') {
            delete next[key];
        }
    });
    return loadAppointments(next);
}

function ensureAppointmentsToolbar() {
    if (!ENABLE_AUTO_TOOLBAR || !allAppointmentsList || appointmentsToolbar) return;
    if (!allAppointmentsList.parentNode) return;

    ensureAppointmentStyles();

    const toolbar = document.createElement('div');
    toolbar.className = 'apt-toolbar';
    toolbar.innerHTML = `
        <select id="aptFilterStatus" class="apt-toolbar-field" aria-label="Filtrar por status">
            <option value="all">Todos os status</option>
            ${Object.entries(statusMap).map(([value, info]) => `<option value="${value}">${info.text}</option>`).join('')}
        </select>
        ${appointmentDateFilter ? '' : '<input type="date" id="aptFilterDate" class="apt-toolbar-field" aria-label="Filtrar por data">'}
        <input type="search" id="aptFilterClient" class="apt-toolbar-field" placeholder="Buscar cliente..." aria-label="Buscar cliente">
        <button type="button" class="btn btn-secondary" id="aptFilterToday">Hoje</button>
        <button type="button" class="btn btn-secondary" id="aptFilterWeek">Próximos 7 dias</button>
        <button type="button" class="btn btn-secondary" id="aptFilterClear"><i class="fas fa-times"></i> Limpar</button>
    `;

    allAppointmentsList.parentNode.insertBefore(toolbar, allAppointmentsList);
    appointmentsToolbar = toolbar;

    toolbar.querySelector('#aptFilterStatus').addEventListener('change', event => {
        applyFilterPatch({ status: event.target.value });
    });

    const dateInput = toolbar.querySelector('#aptFilterDate');
    if (dateInput) {
        dateInput.addEventListener('change', event => {
            applyFilterPatch({ date: event.target.value, start_date: null, end_date: null });
        });
    }

    toolbar.querySelector('#aptFilterClient').addEventListener('input', event => {
        clearTimeout(toolbarSearchTimer);
        const value = event.target.value.trim();
        toolbarSearchTimer = setTimeout(() => applyFilterPatch({ client_name: value }), 400);
    });

    toolbar.querySelector('#aptFilterToday').addEventListener('click', () => {
        applyFilterPatch({ date: getTodayString(), start_date: null, end_date: null });
    });

    toolbar.querySelector('#aptFilterWeek').addEventListener('click', () => {
        applyFilterPatch({ date: null, start_date: getTodayString(), end_date: getDateOffsetString(7) });
    });

    toolbar.querySelector('#aptFilterClear').addEventListener('click', () => {
        loadAppointments({});
    });
}

function syncAppointmentsToolbar() {
    const singleDate = currentFilters.date
        || (currentFilters.start_date && currentFilters.start_date === currentFilters.end_date
            ? currentFilters.start_date : '');

    if (appointmentDateFilter) {
        appointmentDateFilter.value = singleDate;
    }

    if (!appointmentsToolbar) return;

    const statusSelect = appointmentsToolbar.querySelector('#aptFilterStatus');
    const dateInput = appointmentsToolbar.querySelector('#aptFilterDate');
    const clientInput = appointmentsToolbar.querySelector('#aptFilterClient');

    if (statusSelect) statusSelect.value = currentFilters.status || 'all';
    if (dateInput) dateInput.value = singleDate;
    if (clientInput && document.activeElement !== clientInput) {
        clientInput.value = currentFilters.client_name || currentFilters.clientName || '';
    }
}

function renderAppointmentsPagination(data) {
    if (!allAppointmentsList || !allAppointmentsList.parentNode) return;

    ensureAppointmentStyles();

    if (!appointmentsPagination) {
        appointmentsPagination = document.createElement('div');
        appointmentsPagination.className = 'apt-pagination';
        allAppointmentsList.insertAdjacentElement('afterend', appointmentsPagination);
    }

    const total = data.total || 0;
    const limit = data.limit || PAGE_SIZE;
    const offset = data.offset || 0;

    if (total <= limit) {
        appointmentsPagination.innerHTML = total
            ? `<span class="apt-pagination-info">${total} agendamento${total > 1 ? 's' : ''}</span>`
            : '';
        return;
    }

    const page = Math.floor(offset / limit) + 1;
    const pages = Math.ceil(total / limit);

    appointmentsPagination.innerHTML = `
        <button type="button" class="btn btn-secondary" data-page="prev" ${offset <= 0 ? 'disabled' : ''}>
            <i class="fas fa-chevron-left"></i> Anterior
        </button>
        <span class="apt-pagination-info">Página ${page} de ${pages} • ${total} agendamentos</span>
        <button type="button" class="btn btn-secondary" data-page="next" ${offset + limit >= total ? 'disabled' : ''}>
            Próxima <i class="fas fa-chevron-right"></i>
        </button>
    `;

    const goToOffset = newOffset => {
        loadAppointments({ ...currentFilters, offset: newOffset, limit });
        allAppointmentsList.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };

    appointmentsPagination.querySelector('[data-page="prev"]').onclick = () => goToOffset(Math.max(0, offset - limit));
    appointmentsPagination.querySelector('[data-page="next"]').onclick = () => goToOffset(offset + limit);
}

// ============================================================================
// Carregamento de agendamentos
// ============================================================================

function applyAppointmentsResult(data) {
    appState.appointments = data.appointments || [];
    appState.totalAppointments = data.total || 0;
    cacheAppointments(appState.appointments);

    if (allAppointmentsCount) {
        allAppointmentsCount.textContent = data.total ?? appState.appointments.length;
    }

    if (allAppointmentsList) {
        ensureAppointmentsToolbar();
        renderAppointments(appState.appointments, allAppointmentsList);
        syncAppointmentsToolbar();
        renderAppointmentsPagination(data);
    }
}

function buildFilterBody(filters) {
    const body = {};
    const startDate = filters.date || filters.start_date || getTodayString();
    const endDate = filters.date || filters.end_date || getTodayString();
    const clientName = filters.client_name || filters.clientName;

    if (startDate) body.start_date = startDate;
    if (endDate) body.end_date = endDate;
    if (filters.status && filters.status !== 'all') body.status = filters.status;
    if (clientName && clientName.trim()) body.client_name = clientName.trim();
    if (filters.service_id) body.service_id = Number(filters.service_id);

    body.offset = filters.offset || 0;
    body.limit = filters.limit || PAGE_SIZE;

    return body;
}

export async function loadAppointments(filters) {
    const activeFilters = filters === undefined ? { ...currentFilters } : { ...filters };
    currentFilters = activeFilters;

    setLoading(true);

    try {
        const body = buildFilterBody(activeFilters);

        const data = await apiFetch('agendame/appointments', {
            method: 'POST',
            body,
            errorMessage: 'Erro ao carregar agendamentos'
        });

        if ((data.appointments || []).length === 0 && data.total > 0 && body.offset > 0) {
            const lastOffset = Math.floor((data.total - 1) / body.limit) * body.limit;
            if (lastOffset < body.offset) {
                return await loadAppointments({ ...activeFilters, offset: lastOffset });
            }
        }

        applyAppointmentsResult(data);

        if (todayAppointmentsEl && activeFilters.date === getTodayString()) {
            todayAppointmentsEl.textContent = data.total ?? 0;
        }

        return data;
    } catch (error) {
        console.error('Erro ao carregar agendamentos:', error);
        showAlert(error.message || 'Erro ao carregar agendamentos', 'error');

        if (allAppointmentsList) {
            allAppointmentsList.innerHTML = `
                <div class="empty-state">
                    <i class="fas fa-calendar-times"></i>
                    <h3>Erro ao carregar agendamentos</h3>
                    <p>${escapeHtml(error.message || 'Não foi possível carregar os agendamentos')}</p>
                    <button class="btn btn-primary" onclick="window.loadAppointments()">
                        Tentar novamente
                    </button>
                </div>
            `;
        }
        return null;
    } finally {
        setLoading(false);
    }
}

export async function searchAppointments(filters = {}) {
    setLoading(true);
    try {
        const result = await loadAppointments(filters);
        return result;
    } catch (error) {
        console.error('Erro ao buscar agendamentos:', error);
        showAlert(error.message || 'Erro ao buscar agendamentos', 'error');
        return null;
    } finally {
        setLoading(false);
    }
}

export async function loadTodayAppointments() {
    setLoading(true);
    try {
        const data = await apiFetch('agendame/appointments/today', {
            errorMessage: 'Erro ao carregar agendamentos de hoje'
        });

        currentFilters = { date: getTodayString() };
        applyAppointmentsResult(data);

        if (todayAppointmentsEl) {
            todayAppointmentsEl.textContent = data.total ?? (data.appointments || []).length;
        }
        return data;
    } catch (error) {
        console.error('Erro ao carregar agendamentos de hoje:', error);
        showAlert(error.message || 'Erro ao carregar agendamentos de hoje', 'error');
        return null;
    } finally {
        setLoading(false);
    }
}

export async function getUpcomingAppointmentsForDashboard(days = 7) {
    const data = await apiFetch('agendame/appointments/upcoming', {
        query: { days },
        errorMessage: 'Erro ao carregar próximos agendamentos'
    });

    if (Array.isArray(data)) return data;
    return data?.appointments || [];
}

async function fetchUpcomingAppointments(days = 7) {
    const data = await apiFetch('agendame/appointments/upcoming', {
        query: { days },
        errorMessage: 'Erro ao carregar próximos agendamentos'
    });

    const appointments = (data.appointments || []).filter(app => ACTIVE_STATUSES.includes(app.status));

    return {
        ...data,
        appointments,
        total: appointments.length,
        offset: 0,
        limit: appointments.length
    };
}

export async function loadUpcomingAppointments() {
    setLoading(true);
    try {
        const data = await fetchUpcomingAppointments(7);
        currentFilters = { start_date: data.start_date, end_date: data.end_date };
        applyAppointmentsResult(data);
        return data;
    } catch (error) {
        console.error('Erro ao carregar próximos agendamentos:', error);
        showAlert(error.message || 'Erro ao carregar próximos agendamentos', 'error');
        return null;
    } finally {
        setLoading(false);
    }
}

export async function updateNextAppointmentsList() {
    if (!nextAppointmentsList) return;

    try {
        const data = await fetchUpcomingAppointments(7);
        const appointments = data.appointments.slice(0, 5);

        if (appointments.length > 0) {
            renderAppointments(appointments, nextAppointmentsList, true);
        } else {
            nextAppointmentsList.innerHTML = `
                <div class="empty-state">
                    <i class="fas fa-calendar-check"></i>
                    <h3>Nenhum agendamento próximo</h3>
                    <p>Você não tem agendamentos para os próximos 7 dias</p>
                </div>
            `;
        }
    } catch (error) {
        console.error('Erro ao carregar próximos agendamentos:', error);
    }
}

export function reloadAppointments(filters) {
    return loadAppointments(filters);
}

async function refreshAppointmentViews() {
    await loadAppointments();
    if (nextAppointmentsList) {
        await updateNextAppointmentsList();
    }
    if (window.refreshDashboard) {
        window.refreshDashboard();
    }
}

// ============================================================================
// Ações: status e exclusão
// ============================================================================

export async function changeAppointmentStatus(appointmentId, newStatus) {
    if (!statusMap[newStatus]) {
        showAlert('Status inválido', 'error');
        return;
    }

    const confirmations = {
        cancelled: 'Deseja realmente cancelar este agendamento?',
        no_show: 'Marcar este cliente como "não compareceu"?'
    };

    if (confirmations[newStatus] && !window.confirm(confirmations[newStatus])) {
        return;
    }

    setLoading(true);
    try {
        const result = await apiFetch(`agendame/appointments/${appointmentId}/status`, {
            method: 'PUT',
            query: { status: newStatus },
            errorMessage: 'Erro ao atualizar status'
        });

        showAlert(result.message || 'Status atualizado com sucesso!', 'success');
        closeDynamicModal();
        await refreshAppointmentViews();
    } catch (error) {
        console.error('Erro ao atualizar status:', error);
        showAlert(error.message || 'Erro ao atualizar status', 'error');
    } finally {
        setLoading(false);
    }
}

export async function deleteAppointment(appointmentId) {
    const confirmed = window.confirm(
        'Deseja excluir este agendamento definitivamente?\nEssa ação não pode ser desfeita.'
    );
    if (!confirmed) return;

    setLoading(true);
    try {
        const result = await apiFetch(`agendame/appointments/${appointmentId}`, {
            method: 'DELETE',
            errorMessage: 'Erro ao excluir agendamento'
        });

        appointmentsCache.delete(Number(appointmentId));
        showAlert(result.message || 'Agendamento removido com sucesso', 'success');
        closeDynamicModal();
        await refreshAppointmentViews();
    } catch (error) {
        console.error('Erro ao excluir agendamento:', error);
        showAlert(error.message || 'Erro ao excluir agendamento', 'error');
    } finally {
        setLoading(false);
    }
}

// ============================================================================
// WhatsApp
// ============================================================================

function sendWhatsAppReminderById(appointmentId) {
    const appointment = getAppointmentById(appointmentId);
    if (!appointment) {
        showAlert('Agendamento não encontrado', 'error');
        return;
    }

    const d = extractAppointmentData(appointment);
    sendWhatsAppReminder(
        d.appId,
        d.clientPhone,
        d.clientName,
        d.formattedDate,
        d.formattedTime,
        d.serviceName,
        d.servicePrice
    );
}

export function sendWhatsAppReminder(appointmentId, phone, clientName, date = '', time = '', serviceName = '', price = 0) {
    if (!phone) {
        showAlert('Número de telefone não disponível', 'warning');
        return;
    }

    let cleanPhone = phone.toString().replace(/\D/g, '');
    if (cleanPhone.length >= 12 && cleanPhone.startsWith('55')) {
        cleanPhone = cleanPhone.substring(2);
    }

    if (cleanPhone.length >= 10 && cleanPhone.length <= 11) {
        const message = encodeURIComponent(
            `Olá ${clientName}! Lembrete do seu agendamento:\n\n` +
            `📅 *Data:* ${date || 'Não informada'}\n` +
            `⏰ *Horário:* ${time || 'Não informado'}\n` +
            `💇 *Serviço:* ${serviceName || 'Não informado'}\n` +
            `💰 *Valor:* R$ ${formatCurrency(price)}\n\n` +
            `Por favor, confirme sua presença.`
        );

        const whatsappUrl = `https://wa.me/55${cleanPhone}?text=${message}`;
        window.open(whatsappUrl, '_blank');

        markWhatsAppAsSent(appointmentId);
        showAlert('Mensagem pronta para envio! O WhatsApp será aberto.', 'success');
    } else {
        showAlert('Número de telefone inválido. Precisa ter 10 ou 11 dígitos.', 'error');
    }
}

async function markWhatsAppAsSent(appointmentId) {
    try {
        const appointment = getAppointmentById(appointmentId);
        if (appointment) appointment.whatsapp_sent = true;
    } catch (error) {
        console.error('Erro ao marcar WhatsApp como enviado:', error);
    }
}

// ============================================================================
// Detalhes do agendamento
// ============================================================================

export async function viewAppointmentDetails(appointmentId) {
    const appointment = await resolveAppointment(appointmentId);
    if (!appointment) {
        showAlert('Agendamento não encontrado', 'error');
        return;
    }

    const d = extractAppointmentData(appointment);

    const detailsHTML = `
        <div class="appointment-details-modal">
            <div class="detail-section">
                <h4><i class="fas fa-user"></i> Informações do Cliente</h4>
                <div class="detail-grid">
                    <div class="detail-item">
                        <strong>Nome:</strong>
                        <span>${escapeHtml(d.clientName)}</span>
                    </div>
                    <div class="detail-item">
                        <strong>Telefone:</strong>
                        <span>${d.formattedPhone}</span>
                    </div>
                </div>
            </div>

            <div class="detail-section">
                <h4><i class="fas fa-cut"></i> Informações do Serviço</h4>
                <div class="detail-grid">
                    <div class="detail-item">
                        <strong>Serviço:</strong>
                        <span>${escapeHtml(d.serviceName)}</span>
                    </div>
                    <div class="detail-item">
                        <strong>Valor:</strong>
                        <span>R$ ${d.formattedPrice}</span>
                    </div>
                </div>
            </div>

            <div class="detail-section">
                <h4><i class="fas fa-calendar-alt"></i> Data e Hora</h4>
                <div class="detail-grid">
                    <div class="detail-item">
                        <strong>Data:</strong>
                        <span>${d.formattedDate}</span>
                    </div>
                    <div class="detail-item">
                        <strong>Hora:</strong>
                        <span>${d.formattedTime}</span>
                    </div>
                </div>
            </div>

            <div class="detail-section">
                <h4><i class="fas fa-info-circle"></i> Status e Outras Informações</h4>
                <div class="detail-grid">
                    <div class="detail-item">
                        <strong>Status:</strong>
                        <span class="${d.statusInfo.class}">${d.statusInfo.text}</span>
                    </div>
                    <div class="detail-item">
                        <strong>Criado em:</strong>
                        <span>${d.formattedCreatedAt}</span>
                    </div>
                </div>
                ${d.notes ? `
                    <div class="detail-item-full">
                        <strong>Observações:</strong>
                        <p>${escapeHtml(d.notes).replace(/\n/g, '<br>')}</p>
                    </div>
                ` : ''}
            </div>

            <div class="apt-modal-actions">
                ${d.clientPhone ? `
                    <button type="button" class="btn btn-sm btn-whatsapp" onclick="sendWhatsAppReminderById(${d.appId})">
                        <i class="fab fa-whatsapp"></i> WhatsApp
                    </button>` : ''}
                ${buildStatusButtons(d.appId, d.status, true)}
                <button type="button" class="btn btn-sm btn-secondary" onclick="editAppointment(${d.appId})">
                    <i class="fas fa-edit"></i> Editar
                </button>
                <button type="button" class="btn btn-sm btn-secondary" onclick="deleteAppointment(${d.appId})">
                    <i class="fas fa-trash"></i> Excluir
                </button>
            </div>
        </div>
    `;

    showModal('Detalhes do Agendamento', detailsHTML);
}

// ============================================================================
// Edição de agendamento
// ============================================================================

export async function editAppointment(appointmentId) {
    const appointment = await resolveAppointment(appointmentId);
    if (!appointment) {
        showAlert('Agendamento não encontrado', 'error');
        return;
    }

    const d = extractAppointmentData(appointment);
    const availableServices = await fetchServices();

    if (d.serviceId && !availableServices.some(service => service.id === d.serviceId)) {
        availableServices.unshift({ id: d.serviceId, name: d.serviceName, price: d.servicePrice });
    }

    const modal = document.getElementById('editAppointmentModal');
    const idInput = document.getElementById('editAppointmentId');
    const nameInput = document.getElementById('editAppointmentClientName');
    const phoneInput = document.getElementById('editAppointmentClientPhone');
    const serviceSelect = document.getElementById('editAppointmentService');
    const dateInput = document.getElementById('editAppointmentDate');
    const timeInput = document.getElementById('editAppointmentTime');
    const statusSelect = document.getElementById('editAppointmentStatus');
    const notesInput = document.getElementById('editAppointmentNotes');

    if (!modal || !nameInput || !phoneInput || !serviceSelect || !dateInput || !timeInput) {
        console.error('editAppointment: modal estático #editAppointmentModal não encontrado no HTML.');
        showAlert('Modal de edição não encontrado. Verifique o HTML.', 'error');
        return;
    }

    if (idInput) idInput.value = d.appId;
    nameInput.value = appointment.client?.name || appointment.client_name || '';
    phoneInput.value = d.clientPhone || '';

    serviceSelect.innerHTML = '<option value="">Selecione um serviço...</option>' +
        availableServices.map(service => `
            <option value="${service.id}"
                data-price="${parseFloat(service.price || 0)}"
                ${service.id === d.serviceId ? 'selected' : ''}>
                ${escapeHtml(service.name)} - R$ ${parseFloat(service.price || 0).toFixed(2)}
            </option>
        `).join('');

    dateInput.value = normalizeDateOnly(d.appointmentDate);
    timeInput.value = formatTime(d.appointmentTime);

    if (statusSelect) statusSelect.value = d.status || 'scheduled';
    if (notesInput) notesInput.value = d.notes || '';

    modal.classList.add('show');
    closeDynamicModal();
    modal.classList.add('show');

    const form = modal.querySelector('form');
    const saveButton = modal.querySelector('[onclick*="saveAppointmentChanges"]');
    if (form && !saveButton) {
        form.onsubmit = event => {
            event.preventDefault();
            saveAppointmentChanges(idInput?.value);
        };
    }

    bindEditAppointmentForm(appointment);
}

function bindEditAppointmentForm(appointment) {
    const d = extractAppointmentData(appointment);

    const serviceSelect = document.getElementById('editAppointmentService');
    const dateInput = document.getElementById('editAppointmentDate');
    const timeInput = document.getElementById('editAppointmentTime');
    const timesContainer = document.getElementById('editAvailableTimes');

    if (!serviceSelect || !dateInput || !timeInput) return;

    const newServiceSelect = serviceSelect.cloneNode(true);
    serviceSelect.parentNode.replaceChild(newServiceSelect, serviceSelect);
    const newDateInput = dateInput.cloneNode(true);
    dateInput.parentNode.replaceChild(newDateInput, dateInput);

    const svc = document.getElementById('editAppointmentService');
    const dt = document.getElementById('editAppointmentDate');
    const tm = document.getElementById('editAppointmentTime');

    const originalServiceId = String(d.serviceId ?? '');
    const originalDate = normalizeDateOnly(d.appointmentDate);
    const originalTime = formatTime(d.appointmentTime);

    const refreshTimes = () => {
        if (!timesContainer || !tm) return;
        const sameSlot = svc.value === originalServiceId && dt.value === originalDate;

        loadAvailableTimes(svc.value, dt.value, timesContainer, {
            selectedTime: tm.value,
            includeTime: sameSlot ? originalTime : '',
            onSelect: time => { tm.value = time; }
        });
    };

    svc.addEventListener('change', () => {
        const option = svc.selectedOptions[0];
        const pi = document.getElementById('editPrice');
        if (option && option.dataset.price && pi) {
            pi.value = parseFloat(option.dataset.price).toFixed(2);
        }
        refreshTimes();
    });

    dt.addEventListener('change', refreshTimes);
    refreshTimes();
}

export async function saveAppointmentChanges(
    appointmentId = document.getElementById('editAppointmentId')?.value
) {
    appointmentId = Number(appointmentId);

    if (!Number.isInteger(appointmentId) || appointmentId <= 0) {
        showAlert('ID do agendamento inválido', 'error');
        return;
    }

    const readValue = (...ids) => {
        for (const id of ids) {
            const el = document.getElementById(id);
            if (el) return el.value ?? '';
        }
        return '';
    };

    const clientName = readValue('editAppointmentClientName', 'editClientName').trim();
    const clientPhone = readValue('editAppointmentClientPhone', 'editClientPhone').trim();
    const appointmentDateValue = readValue('editAppointmentDate');
    const appointmentTimeValue = readValue('editAppointmentTime');
    const statusValue = readValue('editAppointmentStatus', 'editStatus') || 'scheduled';
    const notesValue = readValue('editAppointmentNotes', 'editNotes').trim();

    if (!clientName) {
        showAlert('Nome do cliente é obrigatório', 'error');
        return;
    }
    if (!clientPhone) {
        showAlert('Telefone do cliente é obrigatório', 'error');
        return;
    }
    if (!appointmentDateValue || !appointmentTimeValue) {
        showAlert('Data e horário são obrigatórios', 'error');
        return;
    }

    const newValues = {
        client_name: clientName,
        client_phone: clientPhone,
        appointment_date: appointmentDateValue,
        appointment_time: appointmentTimeValue,
        status: statusValue,
        notes: notesValue
    };

    const serviceValue = readValue('editAppointmentService', 'editServiceId');
    if (serviceValue) newValues.service_id = parseInt(serviceValue);

    const priceRaw = readValue('editPrice');
    if (priceRaw !== '') {
        const priceValue = parseFloat(priceRaw);
        if (!Number.isNaN(priceValue)) newValues.price = priceValue;
    }

    let updateData = newValues;
    const original = getAppointmentById(appointmentId);

    if (original) {
        const o = extractAppointmentData(original);
        const originalValues = {
            client_name: (original.client?.name || original.client_name || '').trim(),
            client_phone: o.clientPhone.trim(),
            service_id: o.serviceId !== null ? Number(o.serviceId) : null,
            appointment_date: normalizeDateOnly(o.appointmentDate),
            appointment_time: formatTime(o.appointmentTime),
            price: o.servicePrice,
            status: o.status,
            notes: (o.notes || '').trim()
        };

        updateData = {};
        Object.keys(newValues).forEach(key => {
            const changed = key === 'price'
                ? Math.abs(newValues.price - originalValues.price) > 0.005
                : newValues[key] !== originalValues[key];
            if (changed) updateData[key] = newValues[key];
        });

        if (Object.keys(updateData).length === 0) {
            showAlert('Nenhuma alteração para salvar', 'warning');
            return;
        }
    }

    setLoading(true);
    try {
        const result = await apiFetch(`agendame/appointments/${appointmentId}`, {
            method: 'PUT',
            body: updateData,
            errorMessage: 'Erro ao atualizar agendamento'
        });

        showAlert(result.message || 'Agendamento atualizado com sucesso!', 'success');

        const modal = document.getElementById('editAppointmentModal');
        if (modal) modal.classList.remove('show');

        await refreshAppointmentViews();
    } catch (error) {
        console.error('Erro ao atualizar agendamento:', error);
        showAlert(error.message || 'Erro ao atualizar agendamento. Tente novamente.', 'error');
    } finally {
        setLoading(false);
    }
}

// ============================================================================
// Novo agendamento
// ============================================================================

export function openNewAppointmentModal() {
    if (!newAppointmentModal) return;

    ensureAppointmentStyles();
    newAppointmentModal.classList.add('show');

    const today = getTodayString();
    if (appointmentDate) {
        appointmentDate.value = today;
        appointmentDate.min = today;
    }

    if (appointmentClientName) appointmentClientName.value = '';
    if (appointmentClientPhone) appointmentClientPhone.value = '';
    if (appointmentNotes) appointmentNotes.value = '';
    if (appointmentTime) appointmentTime.value = '';
    newAppointmentAvailableTimes = null;

    bindNewAppointmentListeners();
    loadServicesForAppointment().then(refreshNewAppointmentTimes);
}

function bindNewAppointmentListeners() {
    if (newAppointmentListenersBound) return;
    newAppointmentListenersBound = true;

    if (appointmentService) appointmentService.addEventListener('change', refreshNewAppointmentTimes);
    if (appointmentDate) appointmentDate.addEventListener('change', refreshNewAppointmentTimes);
}

function ensureTimesContainer(anchor) {
    let container = document.getElementById('appointmentAvailableTimes');
    if (!container) {
        container = document.createElement('div');
        container.id = 'appointmentAvailableTimes';
        container.className = 'apt-available-times';
        anchor.insertAdjacentElement('afterend', container);
    }
    return container;
}

async function refreshNewAppointmentTimes() {
    if (!appointmentService || !appointmentDate || !appointmentTime) return;

    const container = ensureTimesContainer(appointmentTime);

    const times = await loadAvailableTimes(appointmentService.value, appointmentDate.value, container, {
        selectedTime: appointmentTime.value,
        onSelect: time => { appointmentTime.value = time; }
    });

    if (times === undefined) return;

    newAppointmentAvailableTimes = times;

    if (appointmentTime.tagName === 'SELECT' && times) {
        const current = appointmentTime.value;
        appointmentTime.innerHTML = '<option value="">Selecione um horário...</option>' +
            times.map(time => `<option value="${time}">${time}</option>`).join('');
        if (times.includes(current)) appointmentTime.value = current;
    }
}

async function loadServicesForAppointment() {
    if (!appointmentService) return;

    const services = await fetchServices();

    appointmentService.innerHTML = '<option value="">Selecione um serviço...</option>';

    services.forEach(service => {
        const option = document.createElement('option');
        option.value = service.id;
        option.textContent = `${service.name} - R$ ${parseFloat(service.price || 0).toFixed(2)}`;
        appointmentService.appendChild(option);
    });
}

export async function saveNewAppointment() {
    if (isSavingAppointment) return;

    if (!appointmentClientName?.value.trim()) {
        showAlert('Nome do cliente é obrigatório', 'error');
        return;
    }

    if (!appointmentClientPhone?.value.trim()) {
        showAlert('Telefone do cliente é obrigatório', 'error');
        return;
    }

    const phoneDigits = appointmentClientPhone.value.replace(/\D/g, '');
    if (phoneDigits.length < 10 || phoneDigits.length > 13) {
        showAlert('Telefone inválido. Informe o DDD e o número.', 'error');
        return;
    }

    if (!appointmentService?.value) {
        showAlert('Selecione um serviço', 'error');
        return;
    }

    if (!appointmentDate?.value) {
        showAlert('Data é obrigatória', 'error');
        return;
    }

    if (appointmentDate.value < getTodayString()) {
        showAlert('Não é possível agendar em datas passadas', 'error');
        return;
    }

    if (!appointmentTime?.value) {
        showAlert('Horário é obrigatório', 'error');
        return;
    }

    if (Array.isArray(newAppointmentAvailableTimes)
        && !newAppointmentAvailableTimes.includes(appointmentTime.value)) {
        const proceed = window.confirm(
            'Esse horário não está na lista de horários livres.\nDeseja agendar mesmo assim?'
        );
        if (!proceed) return;
    }

    isSavingAppointment = true;
    setLoading(true);

    try {
        const appointmentData = {
            client_name: appointmentClientName.value.trim(),
            client_phone: appointmentClientPhone.value.trim(),
            service_id: parseInt(appointmentService.value),
            appointment_date: appointmentDate.value,
            appointment_time: appointmentTime.value,
            notes: appointmentNotes?.value.trim() || ''
        };

        const result = await apiFetch('agendame/appointments/create', {
            method: 'POST',
            body: appointmentData,
            errorMessage: 'Erro ao criar agendamento'
        });

        showAlert(result.message || 'Agendamento criado com sucesso!', 'success');
        closeModal('newAppointmentModal');
        await refreshAppointmentViews();
    } catch (error) {
        console.error('Erro ao criar agendamento:', error);
        showAlert(error.message || 'Erro ao criar agendamento. Tente novamente.', 'error');
    } finally {
        isSavingAppointment = false;
        setLoading(false);
    }
}

// ============================================================================
// Horários disponíveis
// ============================================================================

export async function loadAvailableTimes(serviceId, date, container, options = {}) {
    const { onSelect = null, selectedTime = '', includeTime = '' } = options;

    if (!container) return null;

    ensureAppointmentStyles();

    if (!serviceId || !date) {
        container.innerHTML = '<p class="apt-hint">Selecione o serviço e a data para ver os horários livres.</p>';
        return null;
    }

    const requestId = ++availableTimesRequestId;
    container.dataset.requestId = String(requestId);
    container.innerHTML = '<p class="apt-hint">Buscando horários disponíveis...</p>';

    try {
        const data = await apiFetch('agendame/appointments/available-times', {
            query: { service_id: serviceId, date },
            errorMessage: 'Erro ao buscar horários disponíveis'
        });

        if (container.dataset.requestId !== String(requestId)) return undefined;

        const times = [...(data.available_times || [])];
        if (includeTime && !times.includes(includeTime)) {
            times.push(includeTime);
            times.sort();
        }

        if (times.length === 0) {
            container.innerHTML = `<p class="apt-hint">${escapeHtml(data.message || 'Nenhum horário disponível para esta data.')}</p>`;
            return [];
        }

        container.innerHTML = times.map(time => `
            <button type="button" class="apt-time-chip${time === selectedTime ? ' selected' : ''}" data-time="${time}">${time}</button>
        `).join('');

        container.querySelectorAll('.apt-time-chip').forEach(chip => {
            chip.addEventListener('click', () => {
                container.querySelectorAll('.apt-time-chip').forEach(other => other.classList.remove('selected'));
                chip.classList.add('selected');
                if (onSelect) onSelect(chip.dataset.time);
            });
        });

        return times;
    } catch (error) {
        if (container.dataset.requestId !== String(requestId)) return undefined;

        console.error('Erro ao buscar horários disponíveis:', error);
        container.innerHTML = `<p class="apt-hint apt-hint-error">${escapeHtml(error.message)}</p>`;
        return null;
    }
}

// ============================================================================
// Filtro local
// ============================================================================

export function filterLocalAppointments(filters) {
    if (!appState.appointments || appState.appointments.length === 0) {
        return [];
    }

    let filtered = [...appState.appointments];

    if (filters.status && filters.status !== 'all') {
        filtered = filtered.filter(app => app.status === filters.status);
    }

    if (filters.date) {
        const filterDate = normalizeDateOnly(filters.date);
        filtered = filtered.filter(app => {
            const appDate = app.date || app.appointment_date;
            if (!appDate) return false;
            return normalizeDateOnly(appDate) === filterDate;
        });
    }

    if (filters.clientName) {
        const searchTerm = filters.clientName.toLowerCase();
        filtered = filtered.filter(app => {
            const client = app.client || {};
            const name = (client.name || '').toLowerCase();
            const clientName = (app.client_name || '').toLowerCase();
            return name.includes(searchTerm) || clientName.includes(searchTerm);
        });
    }

    if (filters.serviceName) {
        const searchTerm = filters.serviceName.toLowerCase();
        filtered = filtered.filter(app => {
            const service = app.service || {};
            const serviceName = (service.name || '').toLowerCase();
            return serviceName.includes(searchTerm);
        });
    }

    return filtered;
}

// ============================================================================
// Modal dinâmico
// ============================================================================

export function closeDynamicModal() {
    document.querySelectorAll('.modal-overlay').forEach(overlay => {
        if (overlay.querySelector('.modal-dynamic')) overlay.remove();
    });

    if (modalKeyHandler) {
        document.removeEventListener('keydown', modalKeyHandler);
        modalKeyHandler = null;
    }
}

export function showModal(title, content) {
    closeDynamicModal();

    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';

    const modal = document.createElement('div');
    modal.className = 'modal-dynamic';
    modal.innerHTML = `
        <div class="modal-header">
            <h3>${title}</h3>
            <button class="modal-close" onclick="closeDynamicModal()">&times;</button>
        </div>
        <div class="modal-body">
            ${content}
        </div>
    `;

    overlay.appendChild(modal);
    document.body.appendChild(overlay);

    overlay.addEventListener('click', event => {
        if (event.target === overlay) closeDynamicModal();
    });

    modalKeyHandler = event => {
        if (event.key === 'Escape') closeDynamicModal();
    };
    document.addEventListener('keydown', modalKeyHandler);
}

// ============================================================================
// Exportar funções para o escopo global
// ============================================================================

window.loadAppointments = loadAppointments;
window.loadTodayAppointments = loadTodayAppointments;
window.loadUpcomingAppointments = loadUpcomingAppointments;
window.renderAppointments = renderAppointments;
window.getAppointmentById = getAppointmentById;
window.searchAppointments = searchAppointments;
window.sendWhatsAppReminder = sendWhatsAppReminder;
window.sendWhatsAppReminderById = sendWhatsAppReminderById;
window.viewAppointmentDetails = viewAppointmentDetails;
window.editAppointment = editAppointment;
window.saveAppointmentChanges = saveAppointmentChanges;
window.changeAppointmentStatus = changeAppointmentStatus;
window.deleteAppointment = deleteAppointment;
window.loadAvailableTimes = loadAvailableTimes;
window.openNewAppointmentModal = openNewAppointmentModal;
window.saveNewAppointment = saveNewAppointment;
window.reloadAppointments = reloadAppointments;
window.filterLocalAppointments = filterLocalAppointments;
window.updateNextAppointmentsList = updateNextAppointmentsList;
window.showModal = showModal;
window.closeDynamicModal = closeDynamicModal;
