SELECT 
	created_at::date AS attempt_date,
	count(DISTINCT user_id) AS cnt_uniq_user,
	count(attempt_type) AS cnt_all_attempt,
	COALESCE(sum(CASE WHEN attempt_type = 'run' THEN 1 END), 0) AS cnt_run,
	COALESCE(sum(CASE WHEN attempt_type = 'submit' THEN 1 END), 0) AS cnt_submit,
	COALESCE(sum(CASE WHEN attempt_type = 'submit' AND is_correct = 1 THEN 1 END), 0) AS cnt_is_correct,
	round(COALESCE(sum(CASE WHEN attempt_type = 'submit' AND is_correct = 1 THEN 1 END), 0) * 1.0 / NULLIF(COALESCE(sum(CASE WHEN attempt_type = 'submit' THEN 1 END), 0), 0) * 100, 2) AS success_rate_pct 
FROM grader_attempts 
GROUP BY created_at::date
ORDER BY attempt_date ASC;