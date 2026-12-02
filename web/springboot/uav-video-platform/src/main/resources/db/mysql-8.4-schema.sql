CREATE DATABASE IF NOT EXISTS `uav_fullstack_workspace`
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE `uav_fullstack_workspace`;

CREATE TABLE IF NOT EXISTS `uav_video` (
    `id` BIGINT NOT NULL COMMENT '视频 ID（应用生成）',
    `title` VARCHAR(200) NOT NULL COMMENT '视频标题',
    `description` TEXT NULL COMMENT '视频描述',
    `original_filename` VARCHAR(255) NOT NULL COMMENT '上传时的原始文件名',
    `stored_filename` VARCHAR(255) NOT NULL COMMENT '磁盘存储文件名',
    `file_path` VARCHAR(500) NOT NULL COMMENT '相对于视频存储根目录的路径',
    `file_size` BIGINT UNSIGNED NOT NULL COMMENT '文件大小（字节）',
    `content_type` VARCHAR(100) NOT NULL COMMENT '媒体类型',
    `status` VARCHAR(20) NOT NULL DEFAULT 'NORMAL' COMMENT 'NORMAL 或 DELETED',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    `deleted` TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'MyBatis-Plus 逻辑删除标记',
    PRIMARY KEY (`id`),
    KEY `idx_uav_video_deleted_created_at` (`deleted`, `created_at`),
    CONSTRAINT `chk_uav_video_status` CHECK (`status` IN ('NORMAL', 'DELETED')),
    CONSTRAINT `chk_uav_video_file_size` CHECK (`file_size` > 0),
    CONSTRAINT `chk_uav_video_deleted` CHECK (`deleted` IN (0, 1))
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='无人机视频元信息';

CREATE TABLE IF NOT EXISTS `video_analysis_task` (
    `id` BIGINT NOT NULL COMMENT '分析记录 ID（应用生成）',
    `video_id` BIGINT NOT NULL COMMENT '关联视频 ID',
    `remote_task_id` VARCHAR(64) NULL COMMENT 'FastAPI 分析任务 ID',
    `status` VARCHAR(20) NOT NULL COMMENT 'PENDING、RUNNING、COMPLETED 或 FAILED',
    `error_message` VARCHAR(2000) NULL COMMENT '失败原因',
    `submitted_at` DATETIME(6) NOT NULL COMMENT '提交时间',
    `started_at` DATETIME(6) NULL COMMENT '开始推理时间',
    `completed_at` DATETIME(6) NULL COMMENT '完成或失败时间',
    `smoke_detected` TINYINT(1) NULL COMMENT '是否检测到烟雾',
    `fps` DOUBLE NULL,
    `frame_count` INT UNSIGNED NULL,
    `duration_sec` DOUBLE NULL,
    `positive_frame_count` INT UNSIGNED NULL,
    `positive_frame_ratio` DOUBLE NULL,
    `first_detection_sec` DOUBLE NULL,
    `last_detection_sec` DOUBLE NULL,
    `max_confidence` DOUBLE NULL,
    `mean_confidence` DOUBLE NULL,
    `evidence_provenance_json` JSON NULL COMMENT '帧分类与置信度口径版本，旧批次保持 NULL',
    `annotated_video_path` VARCHAR(500) NULL,
    `detection_results_path` VARCHAR(500) NULL,
    `first_keyframe_path` VARCHAR(500) NULL,
    `max_keyframe_path` VARCHAR(500) NULL,
    `last_keyframe_path` VARCHAR(500) NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_video_analysis_remote_task_id` (`remote_task_id`),
    KEY `idx_video_analysis_video_created` (`video_id`, `created_at` DESC),
    CONSTRAINT `fk_video_analysis_video`
        FOREIGN KEY (`video_id`) REFERENCES `uav_video` (`id`),
    CONSTRAINT `chk_video_analysis_status`
        CHECK (`status` IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
    CONSTRAINT `chk_video_analysis_smoke_detected`
        CHECK (`smoke_detected` IS NULL OR `smoke_detected` IN (0, 1)),
    CONSTRAINT `chk_video_analysis_positive_ratio`
        CHECK (`positive_frame_ratio` IS NULL
            OR (`positive_frame_ratio` >= 0 AND `positive_frame_ratio` <= 1))
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='视频烟雾分析任务及结果';

CREATE TABLE IF NOT EXISTS `fire_incident_case` (
    `id` BIGINT NOT NULL COMMENT '火情事件 ID（应用生成）',
    `video_id` BIGINT NOT NULL COMMENT '来源视频 ID',
    `analysis_task_id` BIGINT NOT NULL COMMENT '创建快照时绑定的分析批次 ID',
    `video_title` VARCHAR(200) NOT NULL COMMENT '事件创建时的视频标题快照',
    `original_filename` VARCHAR(255) NOT NULL COMMENT '事件创建时的原始文件名快照',
    `status` VARCHAR(20) NOT NULL COMMENT 'CREATED、READY 或 INCOMPLETE',
    `smoke_detected` TINYINT(1) NULL,
    `fps` DOUBLE NULL,
    `frame_count` INT UNSIGNED NULL,
    `duration_sec` DOUBLE NULL,
    `positive_frame_count` INT UNSIGNED NULL,
    `positive_frame_ratio` DOUBLE NULL,
    `first_detection_sec` DOUBLE NULL,
    `last_detection_sec` DOUBLE NULL,
    `max_confidence` DOUBLE NULL,
    `mean_confidence` DOUBLE NULL,
    `evidence_provenance_json` JSON NULL COMMENT '冻结的帧分类与统计来源，旧事件保持 NULL',
    `simulation` TINYINT(1) NOT NULL DEFAULT 1,
    `missing_data_codes` JSON NOT NULL COMMENT '冻结时缺失的数据代码数组',
    `snapshot_version` INT UNSIGNED NOT NULL DEFAULT 1,
    `snapshot_hash` CHAR(64) NULL COMMENT '冻结快照的 SHA-256',
    `source_completed_at` DATETIME(6) NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `frozen_at` DATETIME(6) NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_fire_incident_analysis_task` (`analysis_task_id`),
    KEY `idx_fire_incident_video_created` (`video_id`, `created_at` DESC),
    KEY `idx_fire_incident_status_created` (`status`, `created_at` DESC),
    CONSTRAINT `fk_fire_incident_video`
        FOREIGN KEY (`video_id`) REFERENCES `uav_video` (`id`),
    CONSTRAINT `fk_fire_incident_analysis_task`
        FOREIGN KEY (`analysis_task_id`) REFERENCES `video_analysis_task` (`id`),
    CONSTRAINT `chk_fire_incident_status`
        CHECK (`status` IN ('CREATED', 'READY', 'INCOMPLETE')),
    CONSTRAINT `chk_fire_incident_smoke_detected`
        CHECK (`smoke_detected` IS NULL OR `smoke_detected` IN (0, 1)),
    CONSTRAINT `chk_fire_incident_simulation`
        CHECK (`simulation` IN (0, 1))
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='不可变火情事件快照主表';

CREATE TABLE IF NOT EXISTS `fire_incident_evidence` (
    `id` BIGINT NOT NULL COMMENT '事件证据 ID（应用生成）',
    `case_id` BIGINT NOT NULL,
    `frame_id` INT UNSIGNED NOT NULL,
    `video_time_sec` DOUBLE NOT NULL,
    `confidence` DOUBLE NOT NULL,
    `bbox_left` DOUBLE NOT NULL,
    `bbox_top` DOUBLE NOT NULL,
    `bbox_right` DOUBLE NOT NULL,
    `bbox_bottom` DOUBLE NOT NULL,
    `image_width` INT UNSIGNED NOT NULL,
    `image_height` INT UNSIGNED NOT NULL,
    `first_detection` TINYINT(1) NOT NULL DEFAULT 0,
    `max_confidence_detection` TINYINT(1) NOT NULL DEFAULT 0,
    `last_detection` TINYINT(1) NOT NULL DEFAULT 0,
    `first_keyframe_path` VARCHAR(500) NULL,
    `max_keyframe_path` VARCHAR(500) NULL,
    `last_keyframe_path` VARCHAR(500) NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_fire_incident_evidence_frame` (`case_id`, `frame_id`),
    KEY `idx_fire_incident_evidence_time` (`case_id`, `video_time_sec`),
    CONSTRAINT `fk_fire_incident_evidence_case`
        FOREIGN KEY (`case_id`) REFERENCES `fire_incident_case` (`id`)
        ON DELETE CASCADE
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='火情事件逐帧检测证据快照';

CREATE TABLE IF NOT EXISTS `fire_incident_location` (
    `id` BIGINT NOT NULL COMMENT '事件定位快照 ID（应用生成）',
    `case_id` BIGINT NOT NULL,
    `status` VARCHAR(32) NOT NULL,
    `detected` TINYINT(1) NOT NULL,
    `geolocated` TINYINT(1) NOT NULL,
    `telemetry_sequence` BIGINT NULL,
    `telemetry_timestamp` DATETIME(6) NULL,
    `drone_latitude` DOUBLE NULL,
    `drone_longitude` DOUBLE NULL,
    `drone_altitude_m` DOUBLE NULL,
    `heading_deg` DOUBLE NULL,
    `gimbal_pitch_deg` DOUBLE NULL,
    `speed_mps` DOUBLE NULL,
    `target_latitude` DOUBLE NULL,
    `target_longitude` DOUBLE NULL,
    `target_altitude_m` DOUBLE NULL,
    `north_offset_m` DOUBLE NULL,
    `east_offset_m` DOUBLE NULL,
    `horizontal_distance_m` DOUBLE NULL,
    `reference_error_m` DOUBLE NULL,
    `simulation` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_fire_incident_location_case` (`case_id`),
    CONSTRAINT `fk_fire_incident_location_case`
        FOREIGN KEY (`case_id`) REFERENCES `fire_incident_case` (`id`)
        ON DELETE CASCADE
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='火情事件无人机与目标定位快照';

CREATE TABLE IF NOT EXISTS `fire_incident_waypoint` (
    `id` BIGINT NOT NULL COMMENT '事件复查航点快照 ID（应用生成）',
    `case_id` BIGINT NOT NULL,
    `sequence_no` INT UNSIGNED NOT NULL,
    `source_id` VARCHAR(100) NULL,
    `label` VARCHAR(200) NOT NULL,
    `latitude` DOUBLE NOT NULL,
    `longitude` DOUBLE NOT NULL,
    `altitude_m` DOUBLE NULL,
    `confidence` DOUBLE NULL,
    `simulation` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_fire_incident_waypoint_sequence` (`case_id`, `sequence_no`),
    CONSTRAINT `fk_fire_incident_waypoint_case`
        FOREIGN KEY (`case_id`) REFERENCES `fire_incident_case` (`id`)
        ON DELETE CASCADE
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='火情事件复查航点快照';

CREATE TABLE IF NOT EXISTS `fire_incident_review` (
    `id` BIGINT NOT NULL PRIMARY KEY,
    `case_id` BIGINT NOT NULL,
    `snapshot_hash` CHAR(64) NOT NULL,
    `previous_review_id` BIGINT NULL,
    `status` VARCHAR(32) NOT NULL,
    `reviewer` VARCHAR(80) NOT NULL COMMENT '本地人工填写，非认证身份',
    `note` VARCHAR(1000) NOT NULL,
    `false_positive_reason` VARCHAR(32) NULL,
    `simulation` TINYINT(1) NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY `idx_fire_review_case_id` (`case_id`, `id`),
    CONSTRAINT `fk_fire_review_case` FOREIGN KEY (`case_id`) REFERENCES `fire_incident_case` (`id`),
    CONSTRAINT `chk_fire_review_status` CHECK (`status` IN ('CONFIRMED','FALSE_POSITIVE','UNCERTAIN'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `fire_agent_run` (
    `id` BIGINT NOT NULL PRIMARY KEY,
    `case_id` BIGINT NOT NULL,
    `analysis_task_id` BIGINT NOT NULL,
    `snapshot_version` INT NOT NULL,
    `snapshot_hash` CHAR(64) NOT NULL,
    `agent_name` VARCHAR(100) NOT NULL,
    `status` VARCHAR(40) NOT NULL,
    `model_provider` VARCHAR(100) NOT NULL,
    `model_name` VARCHAR(200) NOT NULL,
    `prompt_version` VARCHAR(100) NOT NULL,
    `input_json` JSON NULL,
    `output_json` JSON NULL,
    `trace_json` JSON NULL,
    `latency_ms` BIGINT NULL,
    `input_tokens` BIGINT NULL,
    `output_tokens` BIGINT NULL,
    `error_message` VARCHAR(1000) NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `completed_at` DATETIME(6) NULL,
    KEY `idx_fire_agent_case_created` (`case_id`, `created_at`),
    CONSTRAINT `fk_fire_agent_case` FOREIGN KEY (`case_id`) REFERENCES `fire_incident_case` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `fire_agent_tool_call` (
    `id` BIGINT NOT NULL PRIMARY KEY,
    `run_id` BIGINT NOT NULL,
    `tool_name` VARCHAR(100) NOT NULL,
    `arguments_json` JSON NOT NULL,
    `result_json` JSON NULL,
    `status` VARCHAR(40) NOT NULL,
    `latency_ms` BIGINT NOT NULL,
    `error_message` VARCHAR(1000) NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY `idx_fire_agent_tool_run` (`run_id`),
    CONSTRAINT `fk_fire_agent_tool_run` FOREIGN KEY (`run_id`) REFERENCES `fire_agent_run` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Additive migration for existing installations; no historical rows are rewritten.
SET @uav_evidence_ddl = (SELECT IF(COUNT(*) = 0,
'ALTER TABLE video_analysis_task ADD COLUMN evidence_provenance_json JSON NULL', 'SELECT 1')
FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'video_analysis_task' AND column_name = 'evidence_provenance_json');
PREPARE uav_evidence_stmt FROM @uav_evidence_ddl;
EXECUTE uav_evidence_stmt;
DEALLOCATE PREPARE uav_evidence_stmt;

SET @uav_evidence_ddl = (SELECT IF(COUNT(*) = 0,
'ALTER TABLE fire_incident_case ADD COLUMN evidence_provenance_json JSON NULL', 'SELECT 1')
FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'fire_incident_case' AND column_name = 'evidence_provenance_json');
PREPARE uav_evidence_stmt FROM @uav_evidence_ddl;
EXECUTE uav_evidence_stmt;
DEALLOCATE PREPARE uav_evidence_stmt;
