from scripts.setup_neon import READER_ROLE, chinook_statements, mask, reader_url


def test_chinook_statements_exclude_database_level_commands():
    statements = chinook_statements()
    assert sum(s.upper().startswith("CREATE TABLE") for s in statements) == 11
    assert not any(s.upper().startswith(("DROP DATABASE", "CREATE DATABASE", "\\C")) for s in statements)


def test_reader_url_swaps_credentials_and_keeps_options():
    admin = "postgresql://owner:s3cret@ep-x-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"
    url = reader_url(admin, "p@ss/word")
    assert url.startswith(f"postgresql://{READER_ROLE}:p%40ss%2Fword@ep-x-pooler.eu-central-1.aws.neon.tech/neondb")
    assert url.endswith("?sslmode=require")
    assert "owner" not in url and "s3cret" not in url


def test_mask_hides_password():
    assert mask("postgresql://u:topsecret@host/db") == "postgresql://u:****@host/db"


def test_update_env_file_replaces_keys_and_keeps_other_lines(tmp_path):
    from scripts.setup_neon import update_env_file
    env = tmp_path / ".env"
    env.write_text("# comment\nGROQ_API_KEY=gsk_keep\nDATABASE_URL=\nNEON_ADMIN_URL=postgresql://owner:pw@h/db\n",
                   encoding="utf-8")
    update_env_file(env, {"DATABASE_URL": "postgresql://reader:x@h/db", "NEON_ADMIN_URL": "", "NEW_KEY": "1"})
    assert env.read_text(encoding="utf-8").splitlines() == [
        "# comment", "GROQ_API_KEY=gsk_keep", "DATABASE_URL=postgresql://reader:x@h/db", "NEON_ADMIN_URL=", "NEW_KEY=1"]


def test_update_env_file_ignores_commented_keys(tmp_path):
    from scripts.setup_neon import update_env_file
    env = tmp_path / ".env"
    env.write_text("# DATABASE_URL=old\n", encoding="utf-8")
    update_env_file(env, {"DATABASE_URL": "new"})
    assert env.read_text(encoding="utf-8").splitlines() == ["# DATABASE_URL=old", "DATABASE_URL=new"]
