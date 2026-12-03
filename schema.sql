CREATE TABLE grader_attempts (
	user_id text NOT NULL,
	oauth_consumer_key text,
	lis_result_sourcedid text NOT NULL,
	lis_outcome_service_url text NOT NULL,
	is_correct SMALLINT CHECK (is_correct IN (0,1)),
	attempt_type text CHECK (attempt_type IN ('run', 'submit')) NOT NULL,
	created_at timestamp NOT NULL
);