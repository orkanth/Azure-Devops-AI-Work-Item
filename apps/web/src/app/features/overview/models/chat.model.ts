
export interface ChatRequest { 
  question: string;
  conversation_id?: string;
  project_id?: string;
  project_key?: string;
  provider?: 'azure-devops' | 'jira';
}

export interface ChatWorkItem {
  id: number;
  title: string;
  type: string;
  state: string;
  assignedTo?: string;
  assignedToEmail?: string;
  description?: string;
  acceptanceCriteria?: string;
  priority?: string;
  parentId?: number;
  updatedAt?: string;
  url?: string;
}


/**
 * Flexible result returned by AI tools.
 * Supports Azure DevOps, Jira and future integrations.
 */
export interface ChatToolResult {
  [key: string]: any;

  id?: string | number;
  key?: string;
  name?: string;
  title?: string;
  type?: string;
  state?: string;
  project_type_key?: string;
  description?: string;
  url?: string;
}

// Work item returned by the AI generation proposal
export interface GeneratedWorkItem {
  title: string;
  type: string;
  description?: string;
  acceptance_criteria?: string[];
  children?: GeneratedWorkItem[];
}

// Work item successfully published to Azure DevOps
export interface PublishedWorkItem {
  id: number;
  type: string;
  title: string;
  url?: string;
}

export interface PublishingSummary {
  created: number;
  reused: number;
  failed: number;
}

export interface PublishingResult {
  success?: boolean;
  status?: string;
  created?: PublishedWorkItem[];
  reused?: PublishedWorkItem[];
  summary?: PublishingSummary;
  message?: string;
}

export interface GenerationProposal {
  requested_type?: string;
  items?: GeneratedWorkItem[];
}
export interface ChatSource {
  source: string;
  document_id: string;
  file_name: string;
  page_number: number | null;
  chunk_index: number;
}
export interface ChatResponse {
  conversation_id: string;
  status: 'success' | 'error' | 'completed' | 'clarification_required';
  agent_response: string;
  intent?: string | null;
  filters: Record<string, unknown>;
  tool_results: ChatToolResult[];
  sources: ChatSource[];
  clarification_options: Array<Record<string, unknown>>;
  error?: string | null;
  work_item_intent?: string | null;
  proposal?: GenerationProposal | null;
  publish_id?: string | null;
  publishing_result?: PublishingResult | null;
}
