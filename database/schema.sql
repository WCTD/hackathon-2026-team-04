-- ScholarGo Global Scholarship Catalogue & Platform Schema
-- SQLite today. Ordinary SQL types preserved for portability.

CREATE TABLE IF NOT EXISTS countries (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    region TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS scholarships (
    id INTEGER PRIMARY KEY,
    scheme_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    provider_country TEXT NOT NULL DEFAULT 'IN',
    provider_type TEXT NOT NULL DEFAULT 'government',
    description TEXT NOT NULL,
    education_levels TEXT NOT NULL,
    eligible_states TEXT NOT NULL,
    eligible_courses TEXT NOT NULL,
    study_modes TEXT NOT NULL DEFAULT '["regular"]',
    amount TEXT NOT NULL,
    award_amount_min REAL,
    award_amount_max REAL,
    award_currency TEXT NOT NULL DEFAULT 'INR',
    award_period TEXT NOT NULL DEFAULT 'per_year',
    funding_type TEXT NOT NULL DEFAULT 'varies',
    tuition_coverage TEXT NOT NULL DEFAULT '',
    living_allowance TEXT NOT NULL DEFAULT '',
    travel_allowance TEXT NOT NULL DEFAULT '',
    other_benefits TEXT NOT NULL DEFAULT '',
    min_age REAL,
    max_age REAL,
    verification_level TEXT NOT NULL DEFAULT 'date_unverified',
    income_limit_text TEXT NOT NULL,
    max_family_income REAL,
    income_limit_inclusive INTEGER,
    financial_currency TEXT NOT NULL DEFAULT 'INR',
    financial_period TEXT NOT NULL DEFAULT 'per_year',
    academic_grading_scale TEXT NOT NULL DEFAULT 'percentage_100',
    application_open_date TEXT,
    application_deadline TEXT,
    deadline_time TEXT,
    deadline_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    academic_cycle TEXT NOT NULL DEFAULT '',
    application_status TEXT NOT NULL,
    record_status TEXT NOT NULL DEFAULT 'date_unverified',
    citizenship_scope TEXT NOT NULL DEFAULT 'specific',
    residence_scope TEXT NOT NULL DEFAULT 'specific',
    destination_scope TEXT NOT NULL DEFAULT 'specific',
    official_application_url TEXT NOT NULL,
    official_source_url TEXT NOT NULL,
    last_verified TEXT NOT NULL,
    last_reviewed_by INTEGER,
    eligibility_rules TEXT NOT NULL,
    exceptions TEXT NOT NULL,
    verification_notes TEXT NOT NULL,
    rules_json TEXT NOT NULL,
    required_documents_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_archived INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (is_archived IN (0, 1)),
    CHECK (application_status IN ('open', 'upcoming', 'closed', 'date_unverified')),
    CHECK (provider_type IN (
        'national_government', 'state_provincial_government', 'government_ministry',
        'public_university', 'private_university', 'private_foundation',
        'corporate_programme', 'nonprofit', 'international_org',
        'research_institution', 'charitable_trust', 'other',
        'government', 'university', 'foundation', 'corporate'
    )),
    CHECK (record_status IN (
        'draft', 'under_review', 'verified_open', 'upcoming',
        'closed', 'date_unverified', 'expired', 'archived', 'needs_review'
    )),
    CHECK (citizenship_scope IN ('all', 'specific')),
    CHECK (residence_scope IN ('all', 'specific')),
    CHECK (destination_scope IN ('all', 'specific')),
    CHECK (income_limit_inclusive IN (0, 1) OR income_limit_inclusive IS NULL),
    UNIQUE (name, provider)
);

CREATE TABLE IF NOT EXISTS scholarship_citizenship_eligibility (
    scholarship_id INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    rule_type TEXT NOT NULL DEFAULT 'include',
    PRIMARY KEY (scholarship_id, country_code),
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    FOREIGN KEY (country_code) REFERENCES countries(code),
    CHECK (rule_type IN ('include', 'exclude'))
);

CREATE TABLE IF NOT EXISTS scholarship_residence_eligibility (
    scholarship_id INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    rule_type TEXT NOT NULL DEFAULT 'include',
    PRIMARY KEY (scholarship_id, country_code),
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    FOREIGN KEY (country_code) REFERENCES countries(code),
    CHECK (rule_type IN ('include', 'exclude'))
);

CREATE TABLE IF NOT EXISTS scholarship_destination_eligibility (
    scholarship_id INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    PRIMARY KEY (scholarship_id, country_code),
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    FOREIGN KEY (country_code) REFERENCES countries(code)
);

CREATE TABLE IF NOT EXISTS scholarship_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scholarship_id INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    source_label TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'official_guideline',
    is_primary INTEGER NOT NULL DEFAULT 1,
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    CHECK (is_primary IN (0, 1)),
    UNIQUE (scholarship_id, source_url)
);

CREATE TABLE IF NOT EXISTS scholarship_verification_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scholarship_id INTEGER NOT NULL,
    scheme_code TEXT NOT NULL DEFAULT '',
    reviewer_user_id INTEGER,
    action TEXT NOT NULL,
    previous_status TEXT NOT NULL DEFAULT '',
    new_status TEXT NOT NULL DEFAULT '',
    academic_cycle TEXT NOT NULL DEFAULT '',
    verification_notes TEXT NOT NULL DEFAULT '',
    reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS discovery_portals (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    official_url TEXT NOT NULL,
    last_verified TEXT NOT NULL,
    note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',
    preferred_language TEXT NOT NULL DEFAULT 'en',
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (role IN ('student', 'admin')),
    CHECK (preferred_language IN ('en', 'hi'))
);

CREATE TABLE IF NOT EXISTS user_oauth_identities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    provider TEXT NOT NULL,
    provider_subject TEXT NOT NULL,
    email_at_link TEXT NOT NULL DEFAULT '',
    email_verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK (email_verified IN (0, 1)),
    UNIQUE (provider, provider_subject)
);

-- ==========================================
-- SAVED SCHOLARSHIPS
-- ==========================================

CREATE TABLE IF NOT EXISTS saved_scholarships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    scholarship_id INTEGER NOT NULL,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    UNIQUE (user_id, scholarship_id)
);

-- ==========================================
-- APPLICATION TRACKER & CHECKLIST
-- ==========================================

CREATE TABLE IF NOT EXISTS application_tracker (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    scholarship_id INTEGER NOT NULL,
    application_status TEXT NOT NULL DEFAULT 'interested',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    UNIQUE (user_id, scholarship_id),
    CHECK (
        application_status IN (
            'interested', 'preparing', 'submitted', 'under_review',
            'awarded', 'not_awarded', 'withdrawn'
        )
    )
);

CREATE TABLE IF NOT EXISTS application_checklist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracker_id INTEGER NOT NULL,
    task_title TEXT NOT NULL,
    is_completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tracker_id) REFERENCES application_tracker(id) ON DELETE CASCADE,
    CHECK (is_completed IN (0, 1))
);

-- ==========================================
-- AI ASSISTANT STUDENT PROFILES (INDIA + GLOBAL)
-- ==========================================

CREATE TABLE IF NOT EXISTS assistant_profiles (
    user_id INTEGER PRIMARY KEY,
    education TEXT,
    state TEXT,
    course TEXT,
    indian_citizen TEXT,
    current_class INTEGER,
    study_year INTEGER,
    percentage REAL,
    renewal_percentage REAL,
    board_percentile REAL,
    cgpa REAL,
    gate_score REAL,
    income_rupees REAL,
    category TEXT,
    gender TEXT,
    disability_percent REAL,
    special_circumstance TEXT,
    study_mode TEXT,
    aicte_approved TEXT,
    notified_premier_institution TEXT,
    receives_other_scholarship TEXT,
    gap_after_class12 TEXT,
    age_at_admission REAL,
    recognised_institution TEXT,
    already_has_pg TEXT,
    residence_country TEXT,
    citizenship_countries_json TEXT,
    destination_countries_json TEXT,
    grading_scale TEXT,
    gpa_value REAL,
    grade_text TEXT,
    income_amount REAL,
    income_currency TEXT,
    income_period TEXT,
    preferred_language TEXT DEFAULT 'en',
    timezone TEXT DEFAULT 'Asia/Kolkata',
    profile_consent INTEGER NOT NULL DEFAULT 0,
    history_consent INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK (
        receives_other_scholarship IN ('yes', 'no')
        OR receives_other_scholarship IS NULL
    ),
    CHECK (profile_consent IN (0, 1)),
    CHECK (history_consent IN (0, 1))
);

CREATE TABLE IF NOT EXISTS student_citizenships (
    user_id INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    PRIMARY KEY (user_id, country_code),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (country_code) REFERENCES countries(code)
);

CREATE TABLE IF NOT EXISTS student_destinations (
    user_id INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    preference_order INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (user_id, country_code),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (country_code) REFERENCES countries(code)
);

CREATE TABLE IF NOT EXISTS account_assistant_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK (role IN ('user', 'assistant'))
);

CREATE TABLE IF NOT EXISTS anonymous_assistant_memory (
    anonymous_id TEXT PRIMARY KEY,
    profile_json TEXT NOT NULL DEFAULT '{}',
    pending_field TEXT,
    skipped_fields_json TEXT NOT NULL DEFAULT '[]',
    history_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- OFFICIAL EXAM & TEST DATES & IN-APP REMINDERS
-- ==========================================

CREATE TABLE IF NOT EXISTS exam_dates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    conducting_body TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'entrance_exam',
    relevance_note TEXT NOT NULL,
    event_date TEXT,
    event_time TEXT,
    date_window_text TEXT NOT NULL,
    date_status TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    country_code TEXT NOT NULL DEFAULT 'IN',
    official_url TEXT NOT NULL,
    official_source_url TEXT NOT NULL,
    last_verified TEXT NOT NULL,
    verification_notes TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (category IN ('scholarship_exam', 'entrance_exam')),
    CHECK (date_status IN ('open', 'upcoming', 'closed', 'date_unverified'))
);

CREATE TABLE IF NOT EXISTS user_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    target_title TEXT NOT NULL,
    target_date TEXT NOT NULL,
    remind_at TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    note TEXT NOT NULL DEFAULT '',
    is_dismissed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK (target_type IN ('scholarship', 'exam')),
    CHECK (is_dismissed IN (0, 1))
);

-- ==========================================
-- SCHOLARSHIP REPORTS, REVIEWS & ADMIN AUDIT LOGS
-- ==========================================

CREATE TABLE IF NOT EXISTS scholarship_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scholarship_id INTEGER NOT NULL,
    reporter_user_id INTEGER,
    report_type TEXT NOT NULL,
    details TEXT NOT NULL,
    source_url_suggested TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    admin_resolution_note TEXT NOT NULL DEFAULT '',
    resolved_by INTEGER,
    resolved_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE,
    FOREIGN KEY (reporter_user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (resolved_by) REFERENCES users(id) ON DELETE SET NULL,
    CHECK (report_type IN ('incorrect_eligibility', 'broken_link', 'outdated_date', 'wrong_amount', 'duplicate', 'other')),
    CHECK (status IN ('open', 'in_review', 'resolved', 'dismissed'))
);

CREATE TABLE IF NOT EXISTS reviewer_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    author_name TEXT NOT NULL,
    author_role TEXT NOT NULL DEFAULT '',
    comment_text TEXT NOT NULL,
    consent_to_publish INTEGER NOT NULL DEFAULT 0,
    moderation_status TEXT NOT NULL DEFAULT 'pending',
    moderation_note TEXT NOT NULL DEFAULT '',
    moderated_by INTEGER,
    moderated_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (moderated_by) REFERENCES users(id) ON DELETE SET NULL,
    CHECK (consent_to_publish IN (0, 1)),
    CHECK (moderation_status IN ('pending', 'approved', 'rejected', 'hidden'))
);

CREATE TABLE IF NOT EXISTS admin_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_user_id INTEGER NOT NULL,
    record_type TEXT NOT NULL DEFAULT 'scholarship',
    record_id INTEGER NOT NULL,
    scheme_code TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    change_summary TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (admin_user_id) REFERENCES users(id) ON DELETE CASCADE,
    CHECK (action IN (
        'create', 'update', 'archive', 'restore',
        'verify', 'reconcile', 'moderate_review', 'delete_review', 'resolve_report'
    ))
);

-- ==========================================
-- INDEXES ON CORE EXISTING COLUMNS
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_saved_user ON saved_scholarships(user_id);
CREATE INDEX IF NOT EXISTS idx_saved_scholarship_id ON saved_scholarships(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_tracker_scholarship_id ON application_tracker(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_user_oauth_identities_user ON user_oauth_identities(user_id);
CREATE INDEX IF NOT EXISTS idx_scholarship_sources_sch ON scholarship_sources(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_tracker_user ON application_tracker(user_id);
CREATE INDEX IF NOT EXISTS idx_checklist_tracker ON application_checklist(tracker_id);
CREATE INDEX IF NOT EXISTS idx_assistant_profiles_user ON assistant_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_account_assistant_history_user ON account_assistant_history(user_id, id);
CREATE INDEX IF NOT EXISTS idx_anonymous_assistant_memory_updated ON anonymous_assistant_memory(updated_at);
CREATE INDEX IF NOT EXISTS idx_user_reminders_user ON user_reminders(user_id, remind_at);
CREATE INDEX IF NOT EXISTS idx_admin_audit_logs_created ON admin_audit_logs(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_scholarship_reports_status ON scholarship_reports(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reviewer_feedback_status ON reviewer_feedback(moderation_status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_scholarship_verification_history_sch ON scholarship_verification_history(scholarship_id, reviewed_at DESC);
