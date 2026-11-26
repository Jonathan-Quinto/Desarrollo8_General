-- Almacenamiento en la nube (Supabase / PostgreSQL) - proyecto invernadero-ds8
-- Ejecutar en: Supabase > SQL Editor > New query

-- Lecturas de sensores y estado de actuadores (cada 30 s)
create table if not exists public.lecturas (
  id           bigint generated always as identity primary key,
  creado_en    timestamptz not null default now(),
  dispositivo  text not null,
  temperatura  real,
  humedad      real,
  suelo        smallint,
  luz          smallint,
  bomba        boolean,
  ventilador   boolean,
  lampara      boolean,
  ventana      smallint,
  alarma       boolean,
  modo         text
);
create index if not exists lecturas_disp_fecha on public.lecturas (dispositivo, creado_en desc);

-- Registro de eventos: comandos recibidos, alertas y eventos del sistema
create table if not exists public.eventos (
  id           bigint generated always as identity primary key,
  creado_en    timestamptz not null default now(),
  dispositivo  text not null,
  tipo         text not null check (tipo in ('comando', 'alerta', 'sistema')),
  origen       text,          -- auto, dashboard, adafruit, esp32, simulador
  detalle      text not null,
  datos        jsonb
);
create index if not exists eventos_disp_fecha on public.eventos (dispositivo, creado_en desc);
create index if not exists eventos_tipo on public.eventos (tipo);

-- Proyecto academico: el ESP32 inserta y el dashboard lee con la key publica (anon).
-- La key publica NO puede borrar ni modificar.
alter table public.lecturas enable row level security;
alter table public.eventos enable row level security;

create policy "insertar lecturas" on public.lecturas for insert to anon with check (true);
create policy "leer lecturas" on public.lecturas for select to anon using (true);
create policy "insertar eventos" on public.eventos for insert to anon with check (true);
create policy "leer eventos" on public.eventos for select to anon using (true);

-- ===== Consultas de historicos (vistas) =====

-- Promedios por hora
create or replace view public.historico_por_hora with (security_invoker = true) as
select dispositivo,
       date_trunc('hour', creado_en)               as hora,
       round(avg(temperatura)::numeric, 1)          as temp_prom,
       round(max(temperatura)::numeric, 1)          as temp_max,
       round(avg(humedad)::numeric, 1)              as hum_prom,
       round(avg(suelo)::numeric, 0)                as suelo_prom,
       round(avg(luz)::numeric, 0)                  as luz_prom,
       count(*)                                     as lecturas,
       count(*) filter (where bomba)                as lecturas_regando,
       count(*) filter (where alarma)               as lecturas_en_alarma
from public.lecturas
group by dispositivo, date_trunc('hour', creado_en);

-- Minimo, promedio y maximo por dia (hora de Panama)
create or replace view public.resumen_diario with (security_invoker = true) as
select dispositivo,
       (creado_en at time zone 'America/Panama')::date as dia,
       round(min(temperatura)::numeric, 1)             as temp_min,
       round(avg(temperatura)::numeric, 1)             as temp_prom,
       round(max(temperatura)::numeric, 1)             as temp_max,
       round(avg(suelo)::numeric, 0)                   as suelo_prom,
       count(*)                                        as lecturas
from public.lecturas
group by dispositivo, (creado_en at time zone 'America/Panama')::date;

-- Cuantos eventos hay de cada tipo y origen
create or replace view public.conteo_eventos with (security_invoker = true) as
select dispositivo, tipo, origen, count(*) as total, max(creado_en) as ultimo
from public.eventos
group by dispositivo, tipo, origen;

grant select on public.historico_por_hora, public.resumen_diario, public.conteo_eventos to anon;

-- Ejemplos de consultas directas:
-- select * from public.historico_por_hora where dispositivo = 'grupo4-ds8-invernadero' order by hora desc;
-- select * from public.eventos where tipo = 'alerta' order by creado_en desc limit 20;
