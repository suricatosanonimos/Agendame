// app/static/modals.js
import { appState } from './appState.js';
import { API_BASE_URL } from './config.js';
import { closeModal, setLoading, showAlert } from './utils.js';
import {
    loadAppointments,
    loadAvailableTimes,
    updateNextAppointmentsList
} from './appointments.js';

// Horários livres da data/serviço selecionados (null = ainda não consultado)
let newAppointmentAvailableTimes = null;
let formListenersBound = false;
let isSaving = false;

// ----------------------------------------------------------------------------
// Funções auxiliares
// ----------------------------------------------------------------------------

// Data local no formato YYYY-MM-DD (toISOString usa UTC e pode virar o dia)
function getTodayString() {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

function getAuthHeaders(extra = {}) {
    const token = appState.token || sessionStorage.getItem('agendame_token');
    return {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/json',
        ...extra
    };
}

// Extrai a mensagem de erro do FastAPI (detail pode ser texto ou lista)
async function extractErrorMessage(response, fallback) {
    try {
        const data = await response.json();
        if (typeof data.detail === 'string') return data.detail;
        if (Array.isArray(data.detail)) {
            return data.detail.map(item => item.msg).filter(Boolean).join('; ') || fallback;
        }
    } catch (e) {
        // Resposta sem JSON
    }
    return `Erro ${response.status}: ${response.statusText}`;
}

// Serviços da empresa: usa os já carregados ou busca na API
async function getServices() {
    if (appState.services && appState.services.length > 0) {
        return appState.services;
    }

    try {
        const response = await fetch(`${API_BASE_URL}company/services`, {
            method: 'GET',
            headers: getAuthHeaders(),
            credentials: 'include'
        });

        if (response.ok) {
            const data = await response.json();
            return data.services || [];
        }
    } catch (error) {
        console.error('Erro ao carregar serviços:', error);
    }

    return [];
}

// Área onde os horários livres aparecem (criada ao lado do campo de horário)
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

// Consulta e mostra os horários livres do serviço/data escolhidos
async function refreshAvailableTimes(autoSelectFirst = false) {
    const serviceSelect = document.getElementById('appointmentService');
    const dateInput = document.getElementById('appointmentDate');
    const timeInput = document.getElementById('appointmentTime');
    if (!serviceSelect || !dateInput || !timeInput) return;

    const container = ensureTimesContainer(timeInput);

    const times = await loadAvailableTimes(serviceSelect.value, dateInput.value, container, {
        selectedTime: timeInput.value,
        onSelect: time => { timeInput.value = time; }
    });

    // undefined = chegou uma consulta mais nova; ignora esta
    if (times === undefined) return;

    newAppointmentAvailableTimes = times;

    // Se o campo de horário for um <select>, preenche as opções
    if (timeInput.tagName === 'SELECT' && times) {
        const current = timeInput.value;
        timeInput.innerHTML = '<option value="">Selecione um horário...</option>' +
            times.map(time => `<option value="${time}">${time}</option>`).join('');
        if (times.includes(current)) timeInput.value = current;
    }

    // Ao abrir o modal, já deixa o primeiro horário livre selecionado
    if (autoSelectFirst && times && times.length > 0 && !times.includes(timeInput.value)) {
        timeInput.value = times[0];
        const chip = container.querySelector(`[data-time="${times[0]}"]`);
        if (chip) chip.classList.add('selected');
    }
}

// Atualiza os horários livres quando serviço ou data mudam (liga só uma vez)
function bindFormListeners() {
    if (formListenersBound) return;
    formListenersBound = true;

    const serviceSelect = document.getElementById('appointmentService');
    const dateInput = document.getElementById('appointmentDate');

    if (serviceSelect) serviceSelect.addEventListener('change', () => refreshAvailableTimes());
    if (dateInput) dateInput.addEventListener('change', () => refreshAvailableTimes());
}

// ----------------------------------------------------------------------------
// Modal de novo agendamento
// ----------------------------------------------------------------------------

// Abrir modal de novo agendamento
export async function openNewAppointmentModal() {
    // Carregar serviços para o select
    const serviceSelect = document.getElementById('appointmentService');
    if (!serviceSelect) return;

    const services = await getServices();

    if (services.length === 0) {
        showAlert('Carregue os serviços primeiro', 'warning');
        return;
    }

    serviceSelect.innerHTML = '<option value="">Selecione um serviço...</option>';

    services.forEach(service => {
        const isActive = service.is_active !== false;
        const serviceId = service.id || service.service_id;
        const serviceName = service.name || service.service_name || 'Serviço sem nome';
        const servicePrice = parseFloat(service.price || service.service_price || 0);

        if (isActive) {
            const option = document.createElement('option');
            option.value = serviceId;
            option.textContent = `${serviceName} - R$ ${servicePrice.toFixed(2)}`;
            serviceSelect.appendChild(option);
        }
    });

    // Definir data padrão para hoje (e impedir datas passadas)
    const today = getTodayString();
    const dateInput = document.getElementById('appointmentDate');
    if (dateInput) {
        dateInput.value = today;
        dateInput.min = today;
    }

    // O horário é escolhido entre os horários livres (ou digitado)
    const timeInput = document.getElementById('appointmentTime');
    if (timeInput) timeInput.value = '';

    newAppointmentAvailableTimes = null;
    bindFormListeners();

    // Mostrar modal
    const modal = document.getElementById('newAppointmentModal');
    if (modal) {
        modal.classList.add('show');
    }

    // Sem serviço escolhido, mostra apenas a orientação
    refreshAvailableTimes(true);
}

// Salvar novo agendamento INTERNO
export async function saveNewAppointment() {
    if (isSaving) return;

    const clientName = document.getElementById('appointmentClientName').value.trim();
    const clientPhone = document.getElementById('appointmentClientPhone').value.trim();
    const serviceId = document.getElementById('appointmentService').value;
    const appointmentDate = document.getElementById('appointmentDate').value;
    const appointmentTime = document.getElementById('appointmentTime').value;
    const notes = document.getElementById('appointmentNotes').value.trim();

    // Validação
    if (!clientName || !clientPhone || !serviceId || !appointmentDate || !appointmentTime) {
        showAlert('Preencha todos os campos obrigatórios', 'error');
        return;
    }

    // Validar formato do telefone
    const phoneRegex = /^(\d{10,11})$/;
    const cleanPhone = clientPhone.replace(/\D/g, '');
    if (!phoneRegex.test(cleanPhone)) {
        showAlert('Telefone inválido. Use DDD + número (10 ou 11 dígitos)', 'error');
        return;
    }

    // Validar formato da hora
    const timeRegex = /^([01]?[0-9]|2[0-3]):[0-5][0-9]$/;
    if (!timeRegex.test(appointmentTime)) {
        showAlert('Horário inválido. Use formato HH:MM', 'error');
        return;
    }

    // Não permitir datas ou horários que já passaram
    if (appointmentDate < getTodayString()) {
        showAlert('Não é possível agendar em datas passadas', 'error');
        return;
    }

    if (appointmentDate === getTodayString()) {
        const [hours, minutes] = appointmentTime.split(':').map(Number);
        const selected = new Date();
        selected.setHours(hours, minutes, 0, 0);
        if (selected < new Date()) {
            showAlert('Esse horário já passou. Escolha um horário mais à frente.', 'error');
            return;
        }
    }

    // Horário fora da lista de livres: pede confirmação (encaixe manual)
    if (Array.isArray(newAppointmentAvailableTimes)
        && !newAppointmentAvailableTimes.includes(appointmentTime)) {
        const proceed = window.confirm(
            'Esse horário não está na lista de horários livres.\nDeseja agendar mesmo assim?'
        );
        if (!proceed) return;
    }

    isSaving = true;
    setLoading(true);

    try {
        // Rota interna de agendamento (painel da empresa)
        const response = await fetch(`${API_BASE_URL}agendame/appointments/create`, {
            method: 'POST',
            headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
            credentials: 'include',
            body: JSON.stringify({
                client_name: clientName,
                client_phone: clientPhone,
                service_id: parseInt(serviceId),
                appointment_date: appointmentDate,
                appointment_time: appointmentTime,
                notes: notes || null
            })
        });

        if (!response.ok) {
            throw new Error(await extractErrorMessage(response, 'Erro ao criar agendamento'));
        }

        const result = await response.json();

        showAlert(result.message || 'Agendamento criado com sucesso!', 'success');

        // Fechar modal
        const modal = document.getElementById('newAppointmentModal');
        if (modal) modal.classList.remove('show');

        // Limpar formulário e horários sugeridos
        const form = document.getElementById('newAppointmentForm');
        if (form) form.reset();

        const timesContainer = document.getElementById('appointmentAvailableTimes');
        if (timesContainer) timesContainer.innerHTML = '';
        newAppointmentAvailableTimes = null;

        // Recarregar lista de agendamentos (mantém os filtros atuais) e dashboard
        await loadAppointments();
        await updateNextAppointmentsList();

        if (window.refreshDashboard) {
            window.refreshDashboard();
        }

    } catch (error) {
        console.error('Erro ao criar agendamento:', error);
        showAlert(error.message || 'Erro ao criar agendamento', 'error');
    } finally {
        isSaving = false;
        setLoading(false);
    }
}

// Exportar funções para escopo global
window.openNewAppointmentModal = openNewAppointmentModal;
window.saveNewAppointment = saveNewAppointment;
