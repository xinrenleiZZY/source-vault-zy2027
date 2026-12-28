export type OpenApiSchema = {
  $ref?: string;
  type?: string;
  format?: string;
  title?: string;
  description?: string;
  enum?: unknown[];
  default?: unknown;
  items?: OpenApiSchema;
  anyOf?: OpenApiSchema[];
  oneOf?: OpenApiSchema[];
  allOf?: OpenApiSchema[];
  properties?: Record<string, OpenApiSchema>;
  required?: string[];
  nullable?: boolean;
  additionalProperties?: boolean | OpenApiSchema;
};

export type OpenApiParameter = {
  name: string;
  in: "path" | "query" | "header" | "cookie" | string;
  description?: string;
  required?: boolean;
  schema?: OpenApiSchema;
};

export type OpenApiMediaType = {
  schema?: OpenApiSchema;
};

export type OpenApiRequestBody = {
  description?: string;
  required?: boolean;
  content?: Record<string, OpenApiMediaType>;
};

export type OpenApiResponse = {
  description?: string;
  content?: Record<string, OpenApiMediaType>;
};

export type OpenApiOperation = {
  summary?: string;
  description?: string;
  operationId?: string;
  parameters?: OpenApiParameter[];
  requestBody?: OpenApiRequestBody;
  responses?: Record<string, OpenApiResponse>;
};

export type OpenApiDocument = {
  openapi?: string;
  info?: {
    title?: string;
    version?: string;
    description?: string;
  };
  paths?: Record<string, Record<string, OpenApiOperation>>;
  components?: {
    schemas?: Record<string, OpenApiSchema>;
  };
};

export type OpenApiEndpoint = {
  id: string;
  method: string;
  path: string;
  summary: string;
  description?: string;
  operationId?: string;
  parameters: OpenApiParameter[];
  requestBody?: OpenApiRequestBody;
  responses: Record<string, OpenApiResponse>;
};

export type OpenApiGroup = {
  id: string;
  title: string;
  kicker: string;
  description: string;
  endpoints: OpenApiEndpoint[];
};

const HTTP_METHODS = ["get", "post", "put", "patch", "delete", "options", "head"];

const GROUP_DEFINITIONS = [
  {
    id: "api-employees",
    title: "员工资料与考勤",
    kicker: "EMPLOYEES",
    description: "员工列表、详情、资料维护、飞书身份与员工考勤表。",
    match: (path: string) =>
      path.includes("/employees") ||
      path.includes("/employee-attendance") ||
      path.includes("/attendance-group-shifts") ||
      path.includes("/attendance-groups") ||
      path.includes("/shifts"),
  },
  {
    id: "api-worktime",
    title: "工时管理",
    kicker: "WORKTIME",
    description: "月度工时计算、结果读取、任务日志和汇总导出。",
    match: (path: string) => path.includes("/worktime"),
  },
  {
    id: "api-schedule",
    title: "排班管理",
    kicker: "SCHEDULING",
    description: "月度排班、任务提交、排班人工调整和排班导出。",
    match: (path: string) =>
      path.includes("/schedule") || path.includes("/adjustments"),
  },
  {
    id: "api-settings",
    title: "规则、日历与连接",
    kicker: "ATTENDANCE SETTINGS",
    description: "排班规则与绑定、节假日、飞书连接器、审批人与只读同步。",
    match: (path: string) =>
      path.includes("/rules") ||
      path.includes("/rule-bindings") ||
      path.includes("/calendar") ||
      path.includes("/connector") ||
      path.includes("/schedule-approvers") ||
      path.includes("/audit-events"),
  },
  {
    id: "api-platform",
    title: "人事系统与基础接口",
    kicker: "HR PLATFORM",
    description: "人事系统模块元数据、招聘预留模块和服务健康检查。",
    match: () => true,
  },
];

function endpointId(method: string, path: string) {
  const slug = path
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  return `api-${method.toLowerCase()}-${slug}`;
}

export function buildOpenApiGroups(document: OpenApiDocument | null): OpenApiGroup[] {
  if (!document?.paths) return [];

  const grouped = new Map<string, OpenApiEndpoint[]>(
    GROUP_DEFINITIONS.map((definition) => [definition.id, []]),
  );

  for (const [path, pathItem] of Object.entries(document.paths)) {
    for (const method of HTTP_METHODS) {
      const operation = pathItem[method];
      if (!operation) continue;
      const definition =
        GROUP_DEFINITIONS.find((candidate) => candidate.match(path)) ||
        GROUP_DEFINITIONS[GROUP_DEFINITIONS.length - 1];
      grouped.get(definition.id)?.push({
        id: endpointId(method, path),
        method: method.toUpperCase(),
        path,
        summary: operation.summary || operation.operationId || "未提供摘要",
        description: operation.description,
        operationId: operation.operationId,
        parameters: operation.parameters || [],
        requestBody: operation.requestBody,
        responses: operation.responses || {},
      });
    }
  }

  return GROUP_DEFINITIONS.map((definition) => ({
    id: definition.id,
    title: definition.title,
    kicker: definition.kicker,
    description: definition.description,
    endpoints: (grouped.get(definition.id) || []).sort((left, right) =>
      `${left.path}:${left.method}`.localeCompare(`${right.path}:${right.method}`),
    ),
  })).filter((group) => group.endpoints.length > 0);
}

export function flattenOpenApiGroups(groups: OpenApiGroup[]) {
  return groups.flatMap((group) => group.endpoints);
}

export function schemaRefName(schema?: OpenApiSchema): string | null {
  if (!schema?.$ref) return null;
  return schema.$ref.split("/").pop() || schema.$ref;
}

export function resolveSchema(
  document: OpenApiDocument | null,
  schema?: OpenApiSchema,
  seen = new Set<string>(),
): OpenApiSchema | undefined {
  if (!schema?.$ref || !document?.components?.schemas) return schema;
  const name = schemaRefName(schema);
  if (!name || seen.has(name)) return schema;
  const nextSeen = new Set(seen);
  nextSeen.add(name);
  const resolved = document.components.schemas[name];
  return resolved ? resolveSchema(document, resolved, nextSeen) : schema;
}
