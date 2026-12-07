CREATE TABLE IF NOT EXISTS support_task_receipt (
    user_id BIGINT NOT NULL,
    task_id CHAR(36) NOT NULL,
    fingerprint CHAR(64) NOT NULL,
    result JSON,
    PRIMARY KEY (user_id, task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
