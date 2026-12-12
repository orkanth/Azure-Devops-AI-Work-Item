import {
  BadGatewayException,
  BadRequestException,
  Injectable,
  InternalServerErrorException,
  Logger,
  NotFoundException,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { UpdateWorkItemDto } from '../work-items/dto/update-work-item.dto';
import { AzureDevOpsMcpAdapter } from '../azure-devops-mcp-adapter/azure-devops-mcp-adapter.service';
export interface AzureDevOpsWorkItemsQuery {
  page: number;
  pageSize: number;
  search?: string;
  type?: string;
  state?: string;
  sortBy?: 'id' | 'title' | 'state' | 'priority';
  sortOrder?: 'ASC' | 'DESC';
}

export interface AzureDevOpsWorkItemsPage {
  items: AzureDevOpsWorkItem[];
  totalRecords: number;
  page: number;
  pageSize: number;
}

export interface AzureDevOpsWorkItem {
  id: number;
  url: string;
  fields: Record<string, unknown>;
  relations?: Array<{
    rel: string;
    url: string;
  }>;
  isContextOnly?: boolean;
}
interface AzureDevOpsGraphUser {
  displayName?: string;
  mailAddress?: string;
  principalName?: string;
}

interface GraphUsersResponse {
  value?: AzureDevOpsGraphUser[];
}
interface WiqlQueryResponse {
  workItems?: Array<{ id: number }>;
}

interface WorkItemsResponse {
  value?: AzureDevOpsWorkItem[];
}
export interface WorkItemFilters {
  type?: string;
  state?: string;
  assignedTo?: string;
  priority?: number;
  is_assigned?: boolean;

  page?: number;
  pageSize?: number;
  sortBy?: string;
  sortOrder?: 'ASC' | 'DESC';
}

export type AzureDevOpsWorkItemType =
  | 'Epic'
  | 'Feature'
  | 'User Story'
  | 'Task'
  | 'Bug';

export interface CreateAzureDevOpsWorkItemInput {
  type: AzureDevOpsWorkItemType;
  title: string;
  description?: string;
  acceptanceCriteria?: string;
  assignedTo?: string;
  priority?: 'Critical' | 'High' | 'Medium' | 'Low';
  parentId?: number;
  tags?: string;
}
export interface AzureDevOpsWorkItemsPage {
  items: AzureDevOpsWorkItem[];
  totalRecords: number;
  page: number;
  pageSize: number;
}
@Injectable()
export class AzureDevOpsService {
  private readonly logger = new Logger(AzureDevOpsService.name);
  constructor(
    private readonly config: ConfigService,
    private readonly azureDevOpsMcpAdapter: AzureDevOpsMcpAdapter,
  ) {}

  private escapeWiqlValue(value: string): string {
    return value.replace(/'/g, "''");
  }

  async getWorkItems(
    filters: WorkItemFilters = {},
  ): Promise<AzureDevOpsWorkItemsPage> {
    this.validateFilterValue(filters.type, 'Work item type');
    this.validateFilterValue(filters.state, 'State');
    this.validateFilterValue(filters.assignedTo, 'Assigned to');

    if (
      filters.priority !== undefined &&
      ![1, 2, 3, 4].includes(filters.priority)
    ) {
      throw new BadRequestException('Priority must be between 1 and 4.');
    }

    if (filters.is_assigned === false && filters.assignedTo) {
      throw new BadRequestException(
        'Cannot filter by a specific assignee when is_assigned is false.',
      );
    }

    return this.azureDevOpsMcpAdapter.searchWorkItems(filters);
  }

  private getRequiredConfig(name: string): string {
    const value = this.config.get<string>(name)?.trim();

    if (!value) {
      throw new InternalServerErrorException(
        `Missing required environment variable: ${name}`,
      );
    }

    return value;
  }

  async getUserDisplayNames(): Promise<Map<string, string>> {
    const users = await this.azureDevOpsMcpAdapter.listUsers();
    const displayNames = new Map<string, string>();

    for (const user of users) {
      const name = user.displayName?.trim();

      if (!name) continue;

      if (user.email?.trim()) {
        displayNames.set(user.email.trim().toLowerCase(), name);
      }
    }

    return displayNames;
  }

  async searchUsers(query: string) {
    const searchQuery = query.trim();

    if (!searchQuery) {
      throw new BadRequestException('Search query cannot be empty.');
    }

    return this.azureDevOpsMcpAdapter.searchUsers(searchQuery);
  }

  async createWorkItem(
    input: CreateAzureDevOpsWorkItemInput,
  ): Promise<AzureDevOpsWorkItem> {
    return this.azureDevOpsMcpAdapter.createWorkItem(input);
  }

  async updateWorkItem(
    id: number,
    input: UpdateWorkItemDto,
  ): Promise<AzureDevOpsWorkItem> {
    if (!Number.isInteger(id) || id <= 0) {
      throw new BadRequestException('Invalid work item ID.');
    }

    const priorityMap = {
      Critical: 1,
      High: 2,
      Medium: 3,
      Low: 4,
    } as const;

    const hasUpdates = [
      input.title,
      input.description,
      input.acceptanceCriteria,
      input.state,
      input.assignedTo,
      input.priority,
    ].some((value) => value !== undefined);

    if (!hasUpdates) {
      throw new BadRequestException('No fields provided for update.');
    }

    return this.azureDevOpsMcpAdapter.updateWorkItem(id, {
      title: input.title?.trim(),
      description: input.description,
      acceptanceCriteria: input.acceptanceCriteria,
      state: input.state,
      assignedTo: input.assignedTo,
      priority:
        input.priority !== undefined ? priorityMap[input.priority] : undefined,
    });
  }

  async deleteWorkItem(id: number, confirm = false): Promise<void> {
    if (!Number.isInteger(id) || id <= 0) {
      throw new BadRequestException('Invalid work item ID.');
    }

    if (confirm !== true) {
      throw new BadRequestException(
        'Deletion requires explicit human confirmation.',
      );
    }

    await this.azureDevOpsMcpAdapter.deleteWorkItem(id, confirm);
  }

  async bulkDeleteWorkItems(
    ids: number[],
    confirm = false,
  ): Promise<
    Awaited<ReturnType<AzureDevOpsMcpAdapter['bulkDeleteWorkItems']>>
  > {
    if (!Array.isArray(ids) || ids.length === 0) {
      throw new BadRequestException('At least one work item ID is required.');
    }

    if (ids.some((id) => !Number.isInteger(id) || id <= 0)) {
      throw new BadRequestException(
        'Every work item ID must be a positive integer.',
      );
    }

    if (new Set(ids).size !== ids.length) {
      throw new BadRequestException('Duplicate work item IDs are not allowed.');
    }

    if (confirm !== true) {
      throw new BadRequestException(
        'Bulk deletion requires explicit human confirmation.',
      );
    }

    return this.azureDevOpsMcpAdapter.bulkDeleteWorkItems(ids, confirm);
  }
  async findWorkItemIdsByTag(
    tag: string,
    workItemType?: string,
  ): Promise<number[]> {
    const searchTag = tag.trim();

    if (!searchTag) {
      throw new BadRequestException('Tag cannot be empty.');
    }

    return this.azureDevOpsMcpAdapter.findWorkItemIdsByTag(
      searchTag,
      workItemType,
    );
  }

  async findUsersByDisplayName(
    displayName: string,
  ): Promise<AzureDevOpsGraphUser[]> {
    const searchName = displayName.trim();
    if (!searchName) {
      return [];
    }
    const users = await this.azureDevOpsMcpAdapter.searchUsers(searchName);

    return users.filter(
      (user) =>
        user.displayName?.trim().toLowerCase() === searchName.toLowerCase(),
    );
  }

  private validateFilterValue(
    value: string | undefined,
    fieldName: string,
  ): void {
    if (value === undefined) {
      return;
    }

    if (!value.trim()) {
      throw new BadRequestException(`${fieldName} cannot be empty.`);
    }

    if (value.length > 200) {
      throw new BadRequestException(
        `${fieldName} cannot exceed 200 characters.`,
      );
    }
  }

  async getWorkItemById(id: number): Promise<AzureDevOpsWorkItem | null> {
    if (!Number.isInteger(id) || id <= 0) {
      throw new BadRequestException('Invalid work item ID.');
    }

    return this.azureDevOpsMcpAdapter.getWorkItemById(id);
  }

  async getWorkItemTypeStates(workItemType: string): Promise<string[]> {
    return this.azureDevOpsMcpAdapter.getWorkItemTypeStates(workItemType);
  }

  async findWorkItemsByTitle(title: string): Promise<AzureDevOpsWorkItem[]> {
    const searchTitle = title.trim();

    if (!searchTitle) {
      throw new BadRequestException('Parent title cannot be empty.');
    }

    return this.azureDevOpsMcpAdapter.findWorkItemsByTitle(searchTitle);
  }

  getConfiguredProject(): string {
    return this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
  }

  async getWorkItemCounts(): Promise<{
    total: number;
    active: number;
    newItems: number;
    completed: number;
  }> {
    return this.azureDevOpsMcpAdapter.getWorkItemCounts();
  }
}
