
INSERT INTO users (
    name,
    email,
    password_hash,
    role,
    providers,
    is_active,
    created_at,
    updated_at
)
VALUES
(
    'WorkBridge Admin',
    'admin@workbridge.ai',
    'PASTE_ADMIN_BCRYPT_HASH',
    'admin',
    ARRAY['azure-devops', 'jira'],
    TRUE,
    NOW(),
    NOW()
),
(
    'Azure DevOps User',
    'azure@workbridge.ai',
    'PASTE_AZURE_BCRYPT_HASH',
    'user',
    ARRAY['azure-devops'],
    TRUE,
    NOW(),
    NOW()
),
(
    'Jira User',
    'jira@workbridge.ai',
    'PASTE_JIRA_BCRYPT_HASH',
    'user',
    ARRAY['jira'],
    TRUE,
    NOW(),
    NOW()
)
ON CONFLICT (email) DO NOTHING;
