from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS "users" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "username" VARCHAR(120) NOT NULL,
    "email" VARCHAR(120) NOT NULL UNIQUE,
    "password" VARCHAR(100) NOT NULL,
    "business_name" VARCHAR(200) NOT NULL,
    "business_type" VARCHAR(100) NOT NULL,
    "business_slug" VARCHAR(100) UNIQUE,
    "phone" VARCHAR(20) NOT NULL,
    "whatsapp" VARCHAR(20),
    "business_hours" JSON NOT NULL,
    "subscription_active" INT NOT NULL DEFAULT 1,
    "subscription_start" TIMESTAMP,
    "subscription_end" TIMESTAMP,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) /* Modelo para usuários (proprietários de salões) */;
CREATE TABLE IF NOT EXISTS "trial" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "username" VARCHAR(120) NOT NULL,
    "email" VARCHAR(120) NOT NULL UNIQUE,
    "password" VARCHAR(100) NOT NULL,
    "business_name" VARCHAR(200) NOT NULL,
    "business_type" VARCHAR(100) NOT NULL,
    "business_slug" VARCHAR(100) UNIQUE,
    "phone" VARCHAR(20) NOT NULL,
    "whatsapp" VARCHAR(20),
    "business_hours" JSON NOT NULL,
    "subscription_active" INT NOT NULL DEFAULT 1,
    "archived_at" TIMESTAMP,
    "subscription_start" TIMESTAMP,
    "subscription_end" TIMESTAMP,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) /* TrialAccount: Responsavel por amazenar */;
CREATE TABLE IF NOT EXISTS "business_settings" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "whatsapp_message_template" TEXT NOT NULL,
    "time_slot_duration" INT NOT NULL DEFAULT 60,
    "max_daily_appointments" INT NOT NULL DEFAULT 20,
    "min_booking_hours" INT NOT NULL DEFAULT 1,
    "max_booking_days" INT NOT NULL DEFAULT 30,
    "send_reminder_hours" INT NOT NULL DEFAULT 2,
    "send_welcome_message" INT NOT NULL DEFAULT 1,
    "send_confirmation_message" INT NOT NULL DEFAULT 1,
    "custom_domain" VARCHAR(100),
    "custom_logo_url" VARCHAR(500),
    "accept_online_payment" INT NOT NULL DEFAULT 0,
    "payment_methods" JSON NOT NULL,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "user_id" INT UNIQUE REFERENCES "users" ("id") ON DELETE CASCADE,
    "trial_account_id" INT UNIQUE REFERENCES "trial" ("id") ON DELETE CASCADE
) /* Configurações específicas de cada salão */;
CREATE TABLE IF NOT EXISTS "clients" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "full_name" VARCHAR(200) NOT NULL,
    "phone" VARCHAR(20) NOT NULL,
    "total_appointments" INT NOT NULL DEFAULT 0,
    "is_active" INT NOT NULL DEFAULT 1,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "trial_account_id" INT REFERENCES "trial" ("id") ON DELETE CASCADE,
    "user_id" INT REFERENCES "users" ("id") ON DELETE CASCADE
) /* Modelo para clientes dos salões */;
CREATE INDEX IF NOT EXISTS "idx_clients_user_id_bd6541" ON "clients" ("user_id", "phone");
CREATE INDEX IF NOT EXISTS "idx_clients_trial_a_912546" ON "clients" ("trial_account_id", "phone");
CREATE TABLE IF NOT EXISTS "services" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "name" VARCHAR(200) NOT NULL,
    "description" TEXT,
    "price" VARCHAR(40) NOT NULL,
    "duration_minutes" INT NOT NULL DEFAULT 60,
    "is_active" INT NOT NULL DEFAULT 1,
    "order" INT NOT NULL DEFAULT 0,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "trial_account_id" INT REFERENCES "trial" ("id") ON DELETE CASCADE,
    "user_id" INT REFERENCES "users" ("id") ON DELETE CASCADE
) /* Modelo para serviços oferecidos pelos salões */;
CREATE INDEX IF NOT EXISTS "idx_services_user_id_f5af97" ON "services" ("user_id", "is_active");
CREATE INDEX IF NOT EXISTS "idx_services_trial_a_cb6160" ON "services" ("trial_account_id", "is_active");
CREATE TABLE IF NOT EXISTS "appointments" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "appointment_date" DATE NOT NULL,
    "appointment_time" VARCHAR(10) NOT NULL,
    "client_name" VARCHAR(200) NOT NULL,
    "client_phone" VARCHAR(20) NOT NULL,
    "status" VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    "price" VARCHAR(40) NOT NULL,
    "whatsapp_sent" INT NOT NULL DEFAULT 0,
    "whatsapp_message_id" VARCHAR(100),
    "notes" TEXT,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "client_id" INT REFERENCES "clients" ("id") ON DELETE CASCADE,
    "service_id" INT NOT NULL REFERENCES "services" ("id") ON DELETE CASCADE,
    "trial_account_id" INT REFERENCES "trial" ("id") ON DELETE CASCADE,
    "user_id" INT REFERENCES "users" ("id") ON DELETE CASCADE
) /* Modelo para agendamentos */;
CREATE INDEX IF NOT EXISTS "idx_appointment_user_id_e5d541" ON "appointments" ("user_id", "appointment_date", "status");
CREATE INDEX IF NOT EXISTS "idx_appointment_trial_a_9ba78a" ON "appointments" ("trial_account_id", "appointment_date", "status");
CREATE INDEX IF NOT EXISTS "idx_appointment_user_id_0fbffb" ON "appointments" ("user_id", "client_phone");
CREATE INDEX IF NOT EXISTS "idx_appointment_trial_a_64700c" ON "appointments" ("trial_account_id", "client_phone");
CREATE INDEX IF NOT EXISTS "idx_appointment_status_264726" ON "appointments" ("status", "appointment_date");
CREATE TABLE IF NOT EXISTS "aerich" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "version" VARCHAR(255) NOT NULL,
    "app" VARCHAR(100) NOT NULL,
    "content" JSON NOT NULL
);"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        """


MODELS_STATE = (
    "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"
)
