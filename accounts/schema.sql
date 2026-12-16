CREATE SCHEMA IF NOT EXISTS hypatia;
REVOKE ALL ON SCHEMA hypatia FROM PUBLIC;
CREATE TABLE IF NOT EXISTS hypatia.users (
 id text PRIMARY KEY,
 username text NOT NULL,
 name text NOT NULL DEFAULT '',
 password_hash text NOT NULL,
 token_hash bytea UNIQUE,
 token_hint text,
 token_created timestamptz,
 token_used timestamptz,
 created timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS username_unique ON hypatia.users(lower(username));
CREATE TABLE IF NOT EXISTS hypatia.sessions (
 digest bytea PRIMARY KEY,
 account text REFERENCES hypatia.users ON DELETE CASCADE,
 expires timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS hypatia.invites (
 code text PRIMARY KEY,
 created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS hypatia.events (
 happened timestamptz NOT NULL DEFAULT now(),
 action text NOT NULL,
 subject text
);
-- Restrict the application role to account data and thread ownership IDs.
GRANT USAGE ON SCHEMA hypatia TO hypatia_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON hypatia.users, hypatia.invites, hypatia.sessions TO hypatia_app;
GRANT INSERT ON hypatia.events TO hypatia_app;
GRANT SELECT(thread_id,user_id) ON public.thread TO hypatia_app;

-- Runs, TTL and cron records cascade from thread. LangGraph checkpoints do not.
CREATE OR REPLACE FUNCTION hypatia.remove_account(target text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE ids text[];
BEGIN
 IF target = 'owner' THEN RETURN false; END IF;
 DELETE FROM hypatia.users WHERE id=target;
 IF NOT FOUND THEN RETURN false; END IF;
 SELECT array_agg(thread_id) INTO ids FROM public.thread WHERE user_id=target;
 IF EXISTS (SELECT FROM public.runs WHERE thread_id=ANY(ids) AND status IN ('pending','running','queued')) THEN
    RAISE EXCEPTION 'Account still running' USING ERRCODE='55P03';
 END IF;
 DELETE FROM public.checkpoint_writes WHERE thread_id=ANY(ids);
 DELETE FROM public.checkpoint_blobs WHERE thread_id=ANY(ids);
 DELETE FROM public.checkpoints WHERE thread_id=ANY(ids);
 DELETE FROM public.thread WHERE user_id=target;
 INSERT INTO hypatia.events(action,subject) VALUES ('delete account',target);
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION hypatia.remove_account(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION hypatia.remove_account(text) TO hypatia_app;

CREATE TABLE IF NOT EXISTS hypatia.installation(key text PRIMARY KEY, value bytea);
GRANT SELECT ON hypatia.installation TO hypatia_app;

-- Only a keyed fingerprint survives consumption, preventing the same preview
-- from being activated again even after its plaintext invitation is gone.
CREATE TABLE IF NOT EXISTS hypatia.issued (fingerprint bytea PRIMARY KEY);
GRANT INSERT, SELECT ON hypatia.issued TO hypatia_app;
