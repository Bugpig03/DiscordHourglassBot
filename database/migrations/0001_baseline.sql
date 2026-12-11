-- 0001 - Starting point: the database as it was in production on 09/12/2026 (web 3.57.0, bot 3.15.0).
--
-- On a database that already has its tables (production, development), this migration is only recorded as done,
-- never run. On an empty database (tests, new server) it creates every table.
-- Made from a structure-only copy of production: pg_restore --schema-only --no-owner --no-privileges -n public

CREATE TABLE public.bot_command_events (
    id bigint NOT NULL,
    command character varying(32) NOT NULL,
    server_id bigint,
    options character varying(120) DEFAULT ''::character varying NOT NULL,
    success boolean DEFAULT true NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.bot_command_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.bot_command_events_id_seq OWNED BY public.bot_command_events.id;

CREATE TABLE public.bot_logs (
    id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    line text NOT NULL
);

CREATE SEQUENCE public.bot_logs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.bot_logs_id_seq OWNED BY public.bot_logs.id;

CREATE TABLE public.bot_member_snapshots (
    recorded_at timestamp without time zone DEFAULT now() NOT NULL,
    unique_members integer NOT NULL,
    unique_online integer NOT NULL,
    memberships integer NOT NULL,
    servers integer NOT NULL,
    known_members integer NOT NULL
);

CREATE TABLE public.channels (
    channel_id bigint NOT NULL,
    server_id bigint NOT NULL,
    name character varying(255) NOT NULL,
    type character varying(50) NOT NULL,
    last_updated timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.guild_channels (
    server_id bigint NOT NULL,
    channel_id bigint NOT NULL,
    name character varying(100) NOT NULL,
    kind character varying(16) NOT NULL,
    category character varying(100),
    "position" integer DEFAULT 0 NOT NULL,
    can_view boolean DEFAULT false NOT NULL,
    can_send boolean DEFAULT false NOT NULL,
    can_embed boolean DEFAULT false NOT NULL,
    can_attach boolean DEFAULT false NOT NULL
);

CREATE TABLE public.guild_members (
    server_id bigint NOT NULL,
    user_id bigint NOT NULL,
    username character varying(100),
    display_name character varying(100),
    avatar text,
    joined_at timestamp without time zone
);

CREATE TABLE public.guild_meta (
    server_id bigint NOT NULL,
    owner_id bigint,
    locale character varying(16),
    bot_permissions bigint DEFAULT 0 NOT NULL,
    bot_top_role_position integer DEFAULT 0 NOT NULL,
    member_count integer DEFAULT 0 NOT NULL,
    bot_present boolean DEFAULT true NOT NULL,
    synced_at timestamp without time zone DEFAULT now() NOT NULL,
    members_synced_at timestamp without time zone
);

CREATE TABLE public.guild_roles (
    server_id bigint NOT NULL,
    role_id bigint NOT NULL,
    name character varying(100) NOT NULL,
    color integer DEFAULT 0 NOT NULL,
    "position" integer DEFAULT 0 NOT NULL,
    managed boolean DEFAULT false NOT NULL,
    permissions bigint DEFAULT 0 NOT NULL,
    assignable boolean DEFAULT false NOT NULL,
    dangerous boolean DEFAULT false NOT NULL
);

CREATE TABLE public.historical_stats (
    id integer NOT NULL,
    user_id bigint,
    server_id bigint,
    messages integer DEFAULT 0,
    seconds integer DEFAULT 0,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE SEQUENCE public.historical_stats_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.historical_stats_id_seq OWNED BY public.historical_stats.id;

CREATE TABLE public.levelup_state (
    server_id bigint NOT NULL,
    user_id bigint NOT NULL,
    level integer NOT NULL,
    announced_at timestamp without time zone
);

CREATE TABLE public.live_server_status (
    server_id bigint NOT NULL,
    online_count integer DEFAULT 0,
    idle_count integer DEFAULT 0,
    dnd_count integer DEFAULT 0,
    offline_count integer DEFAULT 0,
    voice_count integer DEFAULT 0,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.message_events (
    event_id bigint NOT NULL,
    user_id bigint NOT NULL,
    server_id bigint NOT NULL,
    channel_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    count integer DEFAULT 1,
    is_legacy boolean DEFAULT false
);

CREATE SEQUENCE public.message_events_event_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.message_events_event_id_seq OWNED BY public.message_events.event_id;

CREATE TABLE public.news_articles (
    id integer NOT NULL,
    slug character varying(80) NOT NULL,
    tag character varying(16) DEFAULT 'announce'::character varying NOT NULL,
    title_fr text DEFAULT ''::text NOT NULL,
    title_en text DEFAULT ''::text NOT NULL,
    summary_fr text DEFAULT ''::text NOT NULL,
    summary_en text DEFAULT ''::text NOT NULL,
    body_fr text DEFAULT ''::text NOT NULL,
    body_en text DEFAULT ''::text NOT NULL,
    cover_id integer,
    button_fr character varying(60) DEFAULT ''::character varying NOT NULL,
    button_en character varying(60) DEFAULT ''::character varying NOT NULL,
    button_url text DEFAULT ''::text NOT NULL,
    pinned boolean DEFAULT false NOT NULL,
    in_bar boolean DEFAULT true NOT NULL,
    status character varying(12) DEFAULT 'draft'::character varying NOT NULL,
    publish_at timestamp without time zone,
    expire_at timestamp without time zone,
    views integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint,
    discord_requested_at timestamp without time zone,
    discord_posted_at timestamp without time zone,
    discord_ok boolean,
    discord_detail text
);

CREATE SEQUENCE public.news_articles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.news_articles_id_seq OWNED BY public.news_articles.id;

CREATE TABLE public.news_images (
    id integer NOT NULL,
    mime character varying(32) NOT NULL,
    data bytea NOT NULL,
    width integer,
    height integer,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.news_images_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.news_images_id_seq OWNED BY public.news_images.id;

CREATE TABLE public.news_settings (
    id smallint DEFAULT 1 NOT NULL,
    server_id bigint,
    channel_id bigint,
    mention_role_id bigint,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.patchnote_settings (
    id smallint DEFAULT 1 NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    server_id bigint,
    channel_id bigint,
    scope character varying(8) DEFAULT 'both'::character varying NOT NULL,
    mention_role_id bigint,
    since timestamp without time zone,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.patchnotes (
    id bigint NOT NULL,
    component character varying(8) NOT NULL,
    version character varying(32) NOT NULL,
    title text DEFAULT ''::text NOT NULL,
    released character varying(10),
    body text NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    requested_at timestamp without time zone,
    posted_at timestamp without time zone,
    ok boolean,
    detail text,
    baseline boolean DEFAULT false NOT NULL,
    title_en text DEFAULT ''::text NOT NULL,
    body_en text DEFAULT ''::text NOT NULL
);

CREATE SEQUENCE public.patchnotes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.patchnotes_id_seq OWNED BY public.patchnotes.id;

CREATE TABLE public.presence_history (
    id bigint NOT NULL,
    server_id bigint,
    online_count integer DEFAULT 0,
    idle_count integer DEFAULT 0,
    dnd_count integer DEFAULT 0,
    offline_count integer DEFAULT 0,
    recorded_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE SEQUENCE public.presence_history_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.presence_history_id_seq OWNED BY public.presence_history.id;

CREATE TABLE public.report_requests (
    id bigint NOT NULL,
    server_id bigint NOT NULL,
    kind character varying(8) NOT NULL,
    requested_by bigint,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    done_at timestamp without time zone,
    ok boolean,
    detail text
);

CREATE SEQUENCE public.report_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.report_requests_id_seq OWNED BY public.report_requests.id;

CREATE TABLE public.report_runs (
    server_id bigint NOT NULL,
    kind character varying(8) NOT NULL,
    period_start date NOT NULL,
    sent_at timestamp without time zone DEFAULT now() NOT NULL,
    ok boolean,
    detail text
);

CREATE TABLE public.role_grants (
    server_id bigint NOT NULL,
    user_id bigint NOT NULL,
    role_id bigint NOT NULL,
    granted_at timestamp without time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.server_feature_log (
    id bigint NOT NULL,
    server_id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    feature character varying(16) NOT NULL,
    action character varying(32) NOT NULL,
    actor_id bigint,
    target_id bigint,
    ok boolean DEFAULT true NOT NULL,
    detail text
);

CREATE SEQUENCE public.server_feature_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.server_feature_log_id_seq OWNED BY public.server_feature_log.id;

CREATE TABLE public.server_levelup (
    server_id bigint NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    channel_id bigint,
    same_channel boolean DEFAULT false NOT NULL,
    message text,
    mention boolean DEFAULT true NOT NULL,
    min_level integer DEFAULT 2 NOT NULL,
    every integer DEFAULT 1 NOT NULL,
    with_card boolean DEFAULT true NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.server_managers (
    server_id bigint NOT NULL,
    user_id bigint NOT NULL,
    added_by bigint,
    added_at timestamp without time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.server_reports (
    server_id bigint NOT NULL,
    kind character varying(8) NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    channel_id bigint,
    hour smallint DEFAULT 20 NOT NULL,
    weekday smallint DEFAULT 6 NOT NULL,
    mention_role_id bigint,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.server_role_ladders (
    id bigint NOT NULL,
    server_id bigint NOT NULL,
    "position" integer DEFAULT 0 NOT NULL,
    keep_highest boolean DEFAULT true NOT NULL
);

CREATE SEQUENCE public.server_role_ladders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.server_role_ladders_id_seq OWNED BY public.server_role_ladders.id;

CREATE TABLE public.server_role_rules (
    id bigint NOT NULL,
    server_id bigint NOT NULL,
    "position" integer DEFAULT 0 NOT NULL,
    role_id bigint NOT NULL,
    match character varying(3) DEFAULT 'all'::character varying NOT NULL,
    conditions text NOT NULL
);

CREATE SEQUENCE public.server_role_rules_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.server_role_rules_id_seq OWNED BY public.server_role_rules.id;

CREATE TABLE public.server_role_tiers (
    id bigint NOT NULL,
    ladder_id bigint NOT NULL,
    server_id bigint NOT NULL,
    "position" integer DEFAULT 0 NOT NULL,
    role_id bigint NOT NULL,
    match character varying(3) DEFAULT 'all'::character varying NOT NULL,
    conditions text NOT NULL
);

CREATE SEQUENCE public.server_role_tiers_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.server_role_tiers_id_seq OWNED BY public.server_role_tiers.id;

CREATE TABLE public.server_roles (
    server_id bigint NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    keep_highest boolean DEFAULT false NOT NULL,
    remove_unmet boolean DEFAULT true NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.server_settings (
    server_id bigint NOT NULL,
    timezone character varying(64) DEFAULT 'Europe/Paris'::character varying NOT NULL,
    private boolean DEFAULT false NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_by bigint
);

CREATE TABLE public.servers (
    server_id bigint NOT NULL,
    servername character varying(255),
    avatar character varying(255),
    is_bot_present boolean DEFAULT true,
    first_tracked_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    left_at timestamp without time zone
);

CREATE TABLE public.stats (
    user_id bigint NOT NULL,
    server_id bigint NOT NULL,
    messages integer DEFAULT 0,
    seconds integer DEFAULT 0,
    score integer DEFAULT 0,
    date_creation timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.topgg_votes (
    user_id bigint NOT NULL,
    created_at timestamp without time zone NOT NULL,
    expires_at timestamp without time zone,
    weight smallint DEFAULT 1 NOT NULL,
    source character varying(8) NOT NULL
);

CREATE TABLE public.user_badge_tiers (
    user_id bigint NOT NULL,
    badge character varying(16) NOT NULL,
    tier smallint NOT NULL,
    reached_on date NOT NULL,
    before_tracking boolean DEFAULT false NOT NULL
);

CREATE TABLE public.user_badge_values (
    user_id bigint NOT NULL,
    badge character varying(16) NOT NULL,
    tier smallint NOT NULL,
    value double precision,
    value2 double precision,
    progress real DEFAULT 0 NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

CREATE TABLE public.user_best_records (
    user_id bigint NOT NULL,
    best_rank integer,
    best_rank_on date,
    best_rank_hours real,
    best_30d_seconds bigint,
    best_30d_end date,
    updated_at timestamp without time zone NOT NULL
);

CREATE TABLE public.user_presence (
    user_id bigint NOT NULL,
    status character varying(50) DEFAULT 'offline'::character varying,
    last_updated timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.user_profile_settings (
    user_id bigint NOT NULL,
    accent_color character varying(16) DEFAULT 'blurple'::character varying NOT NULL,
    banner_mode character varying(16) NOT NULL,
    discord_banner character varying(64),
    discord_accent integer,
    favorite_server_id bigint,
    featured_badges text NOT NULL,
    pinned_records text NOT NULL,
    layout text NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    banner_image character varying(32),
    background_image character varying(32),
    background_color character varying(16)
);

CREATE TABLE public.users (
    user_id bigint NOT NULL,
    username character varying(255),
    avatar character varying(255),
    is_bot boolean DEFAULT false NOT NULL
);

CREATE TABLE public.voice_sessions (
    session_id bigint NOT NULL,
    user_id bigint NOT NULL,
    server_id bigint NOT NULL,
    channel_id bigint,
    joined_at timestamp without time zone NOT NULL,
    left_at timestamp without time zone,
    duration_seconds integer DEFAULT 0,
    last_heartbeat timestamp without time zone,
    is_legacy boolean DEFAULT false,
    is_streaming boolean DEFAULT false,
    is_camera_on boolean DEFAULT false
);

CREATE SEQUENCE public.voice_sessions_session_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.voice_sessions_session_id_seq OWNED BY public.voice_sessions.session_id;

CREATE TABLE public.web_accounts (
    user_id bigint NOT NULL,
    first_login_at timestamp without time zone NOT NULL,
    last_login_at timestamp without time zone NOT NULL,
    login_count integer DEFAULT 1 NOT NULL,
    username character varying(100),
    avatar text
);

CREATE TABLE public.web_daily_salt (
    day date NOT NULL,
    salt text NOT NULL
);

CREATE TABLE public.web_entity_views_daily (
    day date NOT NULL,
    kind character varying(16) NOT NULL,
    entity_id character varying(64) NOT NULL,
    views integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_hourly_views (
    day date NOT NULL,
    hour smallint NOT NULL,
    views integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_logins_daily (
    day date NOT NULL,
    user_id bigint NOT NULL
);

CREATE TABLE public.web_pageviews_daily (
    day date NOT NULL,
    page_key character varying(32) NOT NULL,
    views integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_referrers_daily (
    day date NOT NULL,
    domain character varying(80) NOT NULL,
    views integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_searches_daily (
    day date NOT NULL,
    term character varying(40) NOT NULL,
    hits integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_security_events (
    id bigint NOT NULL,
    at timestamp without time zone NOT NULL,
    kind character varying(24) NOT NULL,
    ip character varying(48),
    path character varying(160),
    user_id bigint,
    detail character varying(200),
    hits integer DEFAULT 1 NOT NULL
);

CREATE SEQUENCE public.web_security_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.web_security_events_id_seq OWNED BY public.web_security_events.id;

CREATE TABLE public.web_settings (
    key character varying(64) NOT NULL,
    value text NOT NULL
);

CREATE TABLE public.web_status_daily (
    day date NOT NULL,
    status smallint NOT NULL,
    path_key character varying(80) NOT NULL,
    hits integer DEFAULT 0 NOT NULL
);

CREATE TABLE public.web_visitors_daily (
    day date NOT NULL,
    visitor_hash character(16) NOT NULL,
    is_mobile boolean DEFAULT false NOT NULL,
    lang character varying(4) DEFAULT 'fr'::character varying NOT NULL
);

CREATE TABLE public.wrapped_population (
    year smallint NOT NULL,
    data text NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.wrapped_results (
    year smallint NOT NULL,
    user_id bigint NOT NULL,
    data text NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);

ALTER TABLE ONLY public.bot_command_events ALTER COLUMN id SET DEFAULT nextval('public.bot_command_events_id_seq'::regclass);

ALTER TABLE ONLY public.bot_logs ALTER COLUMN id SET DEFAULT nextval('public.bot_logs_id_seq'::regclass);

ALTER TABLE ONLY public.historical_stats ALTER COLUMN id SET DEFAULT nextval('public.historical_stats_id_seq'::regclass);

ALTER TABLE ONLY public.message_events ALTER COLUMN event_id SET DEFAULT nextval('public.message_events_event_id_seq'::regclass);

ALTER TABLE ONLY public.news_articles ALTER COLUMN id SET DEFAULT nextval('public.news_articles_id_seq'::regclass);

ALTER TABLE ONLY public.news_images ALTER COLUMN id SET DEFAULT nextval('public.news_images_id_seq'::regclass);

ALTER TABLE ONLY public.patchnotes ALTER COLUMN id SET DEFAULT nextval('public.patchnotes_id_seq'::regclass);

ALTER TABLE ONLY public.presence_history ALTER COLUMN id SET DEFAULT nextval('public.presence_history_id_seq'::regclass);

ALTER TABLE ONLY public.report_requests ALTER COLUMN id SET DEFAULT nextval('public.report_requests_id_seq'::regclass);

ALTER TABLE ONLY public.server_feature_log ALTER COLUMN id SET DEFAULT nextval('public.server_feature_log_id_seq'::regclass);

ALTER TABLE ONLY public.server_role_ladders ALTER COLUMN id SET DEFAULT nextval('public.server_role_ladders_id_seq'::regclass);

ALTER TABLE ONLY public.server_role_rules ALTER COLUMN id SET DEFAULT nextval('public.server_role_rules_id_seq'::regclass);

ALTER TABLE ONLY public.server_role_tiers ALTER COLUMN id SET DEFAULT nextval('public.server_role_tiers_id_seq'::regclass);

ALTER TABLE ONLY public.voice_sessions ALTER COLUMN session_id SET DEFAULT nextval('public.voice_sessions_session_id_seq'::regclass);

ALTER TABLE ONLY public.web_security_events ALTER COLUMN id SET DEFAULT nextval('public.web_security_events_id_seq'::regclass);

ALTER TABLE ONLY public.bot_command_events
    ADD CONSTRAINT bot_command_events_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.bot_logs
    ADD CONSTRAINT bot_logs_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.bot_member_snapshots
    ADD CONSTRAINT bot_member_snapshots_pkey PRIMARY KEY (recorded_at);

ALTER TABLE ONLY public.channels
    ADD CONSTRAINT channels_pkey PRIMARY KEY (channel_id);

ALTER TABLE ONLY public.guild_channels
    ADD CONSTRAINT guild_channels_pkey PRIMARY KEY (server_id, channel_id);

ALTER TABLE ONLY public.guild_members
    ADD CONSTRAINT guild_members_pkey PRIMARY KEY (server_id, user_id);

ALTER TABLE ONLY public.guild_meta
    ADD CONSTRAINT guild_meta_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.guild_roles
    ADD CONSTRAINT guild_roles_pkey PRIMARY KEY (server_id, role_id);

ALTER TABLE ONLY public.historical_stats
    ADD CONSTRAINT historical_stats_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.levelup_state
    ADD CONSTRAINT levelup_state_pkey PRIMARY KEY (server_id, user_id);

ALTER TABLE ONLY public.live_server_status
    ADD CONSTRAINT live_server_status_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.message_events
    ADD CONSTRAINT message_events_pkey PRIMARY KEY (event_id);

ALTER TABLE ONLY public.news_articles
    ADD CONSTRAINT news_articles_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.news_articles
    ADD CONSTRAINT news_articles_slug_key UNIQUE (slug);

ALTER TABLE ONLY public.news_images
    ADD CONSTRAINT news_images_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.news_settings
    ADD CONSTRAINT news_settings_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.patchnote_settings
    ADD CONSTRAINT patchnote_settings_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.patchnotes
    ADD CONSTRAINT patchnotes_component_version_key UNIQUE (component, version);

ALTER TABLE ONLY public.patchnotes
    ADD CONSTRAINT patchnotes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.presence_history
    ADD CONSTRAINT presence_history_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.report_requests
    ADD CONSTRAINT report_requests_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_pkey PRIMARY KEY (server_id, kind, period_start);

ALTER TABLE ONLY public.role_grants
    ADD CONSTRAINT role_grants_pkey PRIMARY KEY (server_id, user_id, role_id);

ALTER TABLE ONLY public.server_feature_log
    ADD CONSTRAINT server_feature_log_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.server_levelup
    ADD CONSTRAINT server_levelup_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.server_managers
    ADD CONSTRAINT server_managers_pkey PRIMARY KEY (server_id, user_id);

ALTER TABLE ONLY public.server_reports
    ADD CONSTRAINT server_reports_pkey PRIMARY KEY (server_id, kind);

ALTER TABLE ONLY public.server_role_ladders
    ADD CONSTRAINT server_role_ladders_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.server_role_rules
    ADD CONSTRAINT server_role_rules_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.server_role_tiers
    ADD CONSTRAINT server_role_tiers_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.server_roles
    ADD CONSTRAINT server_roles_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.server_settings
    ADD CONSTRAINT server_settings_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.servers
    ADD CONSTRAINT servernames_pkey PRIMARY KEY (server_id);

ALTER TABLE ONLY public.stats
    ADD CONSTRAINT stats_pkey PRIMARY KEY (user_id, server_id);

ALTER TABLE ONLY public.topgg_votes
    ADD CONSTRAINT topgg_votes_pkey PRIMARY KEY (user_id, created_at);

ALTER TABLE ONLY public.user_badge_tiers
    ADD CONSTRAINT user_badge_tiers_pkey PRIMARY KEY (user_id, badge, tier);

ALTER TABLE ONLY public.user_badge_values
    ADD CONSTRAINT user_badge_values_pkey PRIMARY KEY (user_id, badge);

ALTER TABLE ONLY public.user_best_records
    ADD CONSTRAINT user_best_records_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.user_presence
    ADD CONSTRAINT user_presence_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.user_profile_settings
    ADD CONSTRAINT user_profile_settings_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT usernames_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.voice_sessions
    ADD CONSTRAINT voice_sessions_pkey PRIMARY KEY (session_id);

ALTER TABLE ONLY public.web_accounts
    ADD CONSTRAINT web_accounts_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.web_daily_salt
    ADD CONSTRAINT web_daily_salt_pkey PRIMARY KEY (day);

ALTER TABLE ONLY public.web_entity_views_daily
    ADD CONSTRAINT web_entity_views_daily_pkey PRIMARY KEY (day, kind, entity_id);

ALTER TABLE ONLY public.web_hourly_views
    ADD CONSTRAINT web_hourly_views_pkey PRIMARY KEY (day, hour);

ALTER TABLE ONLY public.web_logins_daily
    ADD CONSTRAINT web_logins_daily_pkey PRIMARY KEY (day, user_id);

ALTER TABLE ONLY public.web_pageviews_daily
    ADD CONSTRAINT web_pageviews_daily_pkey PRIMARY KEY (day, page_key);

ALTER TABLE ONLY public.web_referrers_daily
    ADD CONSTRAINT web_referrers_daily_pkey PRIMARY KEY (day, domain);

ALTER TABLE ONLY public.web_searches_daily
    ADD CONSTRAINT web_searches_daily_pkey PRIMARY KEY (day, term);

ALTER TABLE ONLY public.web_security_events
    ADD CONSTRAINT web_security_events_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.web_settings
    ADD CONSTRAINT web_settings_pkey PRIMARY KEY (key);

ALTER TABLE ONLY public.web_status_daily
    ADD CONSTRAINT web_status_daily_pkey PRIMARY KEY (day, status, path_key);

ALTER TABLE ONLY public.web_visitors_daily
    ADD CONSTRAINT web_visitors_daily_pkey PRIMARY KEY (day, visitor_hash);

ALTER TABLE ONLY public.wrapped_population
    ADD CONSTRAINT wrapped_population_pkey PRIMARY KEY (year);

ALTER TABLE ONLY public.wrapped_results
    ADD CONSTRAINT wrapped_results_pkey PRIMARY KEY (year, user_id);

CREATE INDEX guild_members_user ON public.guild_members USING btree (user_id);

CREATE INDEX guild_meta_owner ON public.guild_meta USING btree (owner_id);

CREATE INDEX idx_bot_command_events_created ON public.bot_command_events USING btree (created_at);

CREATE INDEX idx_channels_server ON public.channels USING btree (server_id);

CREATE INDEX idx_channels_type ON public.channels USING btree (type);

CREATE INDEX idx_message_events_created_at ON public.message_events USING btree (created_at);

CREATE INDEX idx_message_events_server_channel ON public.message_events USING btree (server_id, channel_id);

CREATE INDEX idx_message_events_server_created ON public.message_events USING btree (server_id, created_at);

CREATE INDEX idx_message_events_user_created ON public.message_events USING btree (user_id, created_at);

CREATE INDEX idx_message_events_user_server ON public.message_events USING btree (user_id, server_id);

CREATE INDEX idx_presence_history_time ON public.presence_history USING btree (recorded_at);

CREATE INDEX idx_voice_sessions_active ON public.voice_sessions USING btree (left_at) WHERE (left_at IS NULL);

CREATE INDEX idx_voice_sessions_joined_at ON public.voice_sessions USING btree (joined_at);

CREATE INDEX idx_voice_sessions_server_channel ON public.voice_sessions USING btree (server_id, channel_id);

CREATE INDEX idx_voice_sessions_server_joined ON public.voice_sessions USING btree (server_id, joined_at);

CREATE INDEX idx_voice_sessions_user_joined ON public.voice_sessions USING btree (user_id, joined_at);

CREATE INDEX idx_voice_sessions_user_server ON public.voice_sessions USING btree (user_id, server_id);

CREATE INDEX report_requests_pending ON public.report_requests USING btree (created_at) WHERE (done_at IS NULL);

CREATE INDEX server_feature_log_created ON public.server_feature_log USING btree (created_at);

CREATE INDEX server_feature_log_server ON public.server_feature_log USING btree (server_id, created_at DESC);

CREATE INDEX server_managers_user ON public.server_managers USING btree (user_id);

CREATE INDEX server_role_ladders_server ON public.server_role_ladders USING btree (server_id, "position");

CREATE INDEX server_role_rules_server ON public.server_role_rules USING btree (server_id, "position");

CREATE INDEX server_role_tiers_server ON public.server_role_tiers USING btree (server_id, ladder_id, "position");

CREATE INDEX topgg_votes_created ON public.topgg_votes USING btree (created_at);

CREATE INDEX user_badge_tiers_badge_reached ON public.user_badge_tiers USING btree (badge, reached_on DESC);

CREATE INDEX user_badge_values_badge_tier ON public.user_badge_values USING btree (badge, tier);

CREATE INDEX web_security_events_at ON public.web_security_events USING btree (at);

CREATE INDEX web_security_events_kind_at ON public.web_security_events USING btree (kind, at);
