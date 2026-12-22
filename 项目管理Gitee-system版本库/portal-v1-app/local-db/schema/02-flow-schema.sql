CREATE TABLE IF NOT EXISTS flow_template (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code varchar(64) NOT NULL UNIQUE,
    name varchar(100) NOT NULL,
    description varchar(500),
    form_schema jsonb NOT NULL DEFAULT '{}'::jsonb,
    approver_rule jsonb NOT NULL DEFAULT '{}'::jsonb,
    version integer NOT NULL DEFAULT 1,
    enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS flow_instance (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    template_code varchar(64) NOT NULL REFERENCES flow_template(code) ON DELETE RESTRICT,
    title varchar(200) NOT NULL,
    applicant_id varchar(128) NOT NULL,
    applicant_name varchar(100),
    status varchar(32) NOT NULL DEFAULT 'running',
    current_step integer NOT NULL DEFAULT 1,
    form_data jsonb NOT NULL DEFAULT '{}'::jsonb,
    started_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
);

CREATE TABLE IF NOT EXISTS flow_task (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    instance_id uuid NOT NULL REFERENCES flow_instance(id) ON DELETE CASCADE,
    step_no integer NOT NULL DEFAULT 1,
    step_name varchar(100) NOT NULL,
    assignee_id varchar(128) NOT NULL,
    assignee_name varchar(100),
    status varchar(32) NOT NULL DEFAULT 'pending',
    action_comment text,
    transferred_to varchar(128),
    created_at timestamptz NOT NULL DEFAULT now(),
    acted_at timestamptz
);

CREATE TABLE IF NOT EXISTS flow_task_log (
    id bigserial PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES flow_instance(id) ON DELETE CASCADE,
    task_id uuid REFERENCES flow_task(id) ON DELETE SET NULL,
    actor_id varchar(128) NOT NULL,
    actor_name varchar(100),
    action varchar(32) NOT NULL,
    comment text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS flow_attachment_ref (
    id bigserial PRIMARY KEY,
    instance_id uuid NOT NULL REFERENCES flow_instance(id) ON DELETE CASCADE,
    file_id uuid NOT NULL,
    file_name varchar(255),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_flow_instance_applicant ON flow_instance(applicant_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_flow_instance_status ON flow_instance(status, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_flow_task_assignee ON flow_task(assignee_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_flow_task_instance ON flow_task(instance_id, step_no);

INSERT INTO flow_template (code, name, description, form_schema, approver_rule)
VALUES
('leave', '请假', '员工请假申请', '{"fields":["start_at","end_at","reason"]}'::jsonb, '{"type":"specified_user"}'::jsonb),
('overtime', '加班', '加班申请', '{"fields":["start_at","hours","reason"]}'::jsonb, '{"type":"specified_user"}'::jsonb),
('expense', '报销', '费用报销申请', '{"fields":["amount","category","reason"]}'::jsonb, '{"type":"specified_user"}'::jsonb),
('purchase', '采购', '采购申请', '{"fields":["item","quantity","amount","reason"]}'::jsonb, '{"type":"department_leader"}'::jsonb),
('contract_seal', '合同用印', '合同用印申请', '{"fields":["contract_name","counterparty","reason"]}'::jsonb, '{"type":"role"}'::jsonb),
('permission', '权限申请', '系统权限申请', '{"fields":["system","permission","reason"]}'::jsonb, '{"type":"specified_user"}'::jsonb),
('loan', '借款', '借款申请', '{"fields":["amount","purpose","repay_date"]}'::jsonb, '{"type":"department_leader"}'::jsonb),
('general', '通用审批', '通用事项审批', '{"fields":["subject","content"]}'::jsonb, '{"type":"specified_user"}'::jsonb)
ON CONFLICT (code) DO NOTHING;
