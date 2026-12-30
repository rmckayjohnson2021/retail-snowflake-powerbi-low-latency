# Set up and test a local Snowflake connection

Use the repository virtual environment. On 2026-12-30, its Python 3.15.2
successfully imported Snowflake connector 4.8.1, and `pip check` reported no
broken requirements. These local checks do not establish server connectivity.

## Account prerequisites

Current project choice: the user selected an AWS Enterprise trial account.
Live connection verification succeeded in `AWS_US_EAST_2`. The original
Azure Standard target below is retained as the initial design context; it does
not block use of the user-selected account.

The project targets a Snowflake free trial on Microsoft Azure, Standard Edition.
Check the actual account cloud, edition, remaining balance, and expiry in
Snowsight before provisioning laboratory resources. Account creation within an
organization and self-service trial signup are different workflows; do not
assume an additional organization account receives its own free trial balance.

## Local profile

Add a named profile to `%USERPROFILE%\.snowflake\connections.toml`, outside
the repository. Preserve other profiles. Use the account identifier provided by
Snowsight, usually `organization-account`, without a URL scheme or
`.snowflakecomputing.com` suffix. Use your Snowflake login name.

For a password and authenticator-code login, if permitted by the account policy:

```toml
[retail_lab]
account = "YOUR_ORGANIZATION-YOUR_ACCOUNT"
user = "YOUR_LOGIN_NAME"
authenticator = "username_password_mfa"
```

Do not save the example placeholders as working credentials. Do not add a
password or MFA code to this file. Run the following command in your own terminal:

```powershell
.\.venv\Scripts\python.exe scripts/lab.py check-connection --connection-name retail_lab --prompt-password --prompt-mfa
```

The two prompts hide input and do not save it. Generate the authenticator code
immediately before entering it. Passkeys and other authentication policies may
require a different approved connector authentication method.

For configured browser SSO, use `authenticator = "externalbrowser"` instead,
and omit both prompt flags. Do not assume a normal Snowsight web login means
external-browser SSO is configured. A selected profile can also contain an
approved key-pair or token configuration supported by the connector.

Set an explicit role in the local profile if needed. Without a role override,
the account user's default role is used. Later build operations need appropriate
lab administration privileges; successful login does not establish those grants.

The verified local profile uses `authenticator = "snowflake"` for the current
account's password login. To reconnect securely from your terminal:

```powershell
.\.venv\Scripts\python.exe scripts/lab.py check-connection --connection-name retail_lab --prompt-password
```

The password is read only for the current process. If the account later requires
MFA, use its approved MFA configuration and the additional prompt as appropriate.

## What the check establishes

The command reads the server version, region, and whether a standard administrator
role is selected, then checks visibility of `RETAIL_LAB_WH` and
`RETAIL_ANALYTICS_LAB`. If visible, it reports warehouse size, state,
auto-suspend/resume, generation when available, and whether a resource monitor
is assigned. It does not print the account, username, role name, or monitor name.

The check issues only SELECT/SHOW metadata statements; it does not explicitly
select or resume a warehouse, create objects, generate data, or benchmark.
A profile that supplies a warehouse may establish a warehouse context at login.
Missing objects are reported as not visible and do not fail login verification.
Generation may be null when SHOW does not expose that field. Edition, trial
status, billing balance, and object-level privileges still require verification.

An environment-based alternative requires `SNOWFLAKE_ACCOUNT`,
`SNOWFLAKE_USER`, and an explicit `SNOWFLAKE_AUTHENTICATOR`. Optional role,
password, passcode, token, and key-file settings are supported. Set
`SNOWFLAKE_CONNECTION_NAME=retail_lab` to select a profile for subsequent commands;
environment credentials are not merged into a selected profile. `.env` files
are not automatically loaded.

References: [Snowflake Python connection and authentication documentation](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-connect),
[trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account),
and [organization account creation](https://docs.snowflake.com/en/user-guide/organizations-manage-accounts-create).
