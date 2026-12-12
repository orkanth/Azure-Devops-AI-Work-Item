import {
  BadGatewayException,
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';

import {
  AzureDevOpsWorkItem,
  CreateAzureDevOpsWorkItemInput,
  WorkItemFilters,
} from '../azure-devops/azure-devops.service';
import { AzureDevOpsMcpService } from '../azure-devops-mcp/azure-devops-mcp.service';

type JsonRecord = Record<string, unknown>;

export interface AzureDevOpsUser {
  displayName: string;
  email: string;
}
export interface UpdateAzureDevOpsWorkItemInput {
  title?: string;
  description?: string;
  acceptanceCriteria?: string;
  state?: string;
  assignedTo?: string;
  priority?: number;
}
export interface BulkDeleteAzureDevOpsWorkItemsResult {
  success: boolean;
  operation: 'bulk_delete';
  requested_count: number;
  deleted_count: number;
  failed_count: number;
  results: Array<{
    work_item_id: number;
    success: boolean;
    status_code?: number | null;
    error?: string;
  }>;
}
@Injectable()
export class AzureDevOpsMcpAdapter {
  constructor(private readonly mcpService: AzureDevOpsMcpService) {}

  private asRecord(value: unknown): JsonRecord | undefined {
    return typeof value === 'object' && value !== null && !Array.isArray(value)
      ? (value as JsonRecord)
      : undefined;
  }

  private throwIfFailed(result: JsonRecord): void {
    if (result.success === false || result.status === 'error') {
      throw new BadGatewayException(
        String(
          result.message ??
            result.error ??
            'Azure DevOps MCP operation failed.',
        ),
      );
    }
  }

  private toWorkItem(value: unknown): AzureDevOpsWorkItem {
    const response = this.asRecord(value);

    if (!response) {
      throw new BadGatewayException(
        'Invalid work-item response from Azure DevOps MCP.',
      );
    }

    this.throwIfFailed(response);

    // The Python get tool returns the raw Azure response
    // inside the "work_item" property.
    const raw = this.asRecord(response.work_item) ?? response;
    const fields = this.asRecord(raw.fields);

    if (typeof raw.id !== 'number' || typeof raw.url !== 'string' || !fields) {
      throw new BadGatewayException(
        'Azure DevOps MCP returned an incomplete work item.',
      );
    }

    return {
      id: raw.id,
      url: raw.url,
      fields,
      relations: Array.isArray(raw.relations)
        ? (raw.relations as AzureDevOpsWorkItem['relations'])
        : [],
    };
  }

  private extractArray(result: unknown, keys: string[]): unknown[] {
    if (Array.isArray(result)) {
      return result;
    }

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Unexpected collection response from Azure DevOps MCP.',
      );
    }

    this.throwIfFailed(response);

    for (const key of keys) {
      if (Array.isArray(response[key])) {
        return response[key] as unknown[];
      }
    }

    throw new BadGatewayException(
      'Azure DevOps MCP response did not contain the expected collection.',
    );
  }

  async findWorkItemIdsByTag(
    tag: string,
    workItemType = 'Epic',
  ): Promise<number[]> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_find_work_item_ids_by_tag',
      {
        tag,
        work_item_type: workItemType,
      },
    );

    const values = this.extractArray(result, [
      'ids',
      'work_item_ids',
      'workItems',
    ]);

    return values
      .map((value) => {
        if (typeof value === 'number') return value;

        const record = this.asRecord(value);
        return record?.id;
      })
      .filter(
        (id): id is number =>
          typeof id === 'number' && Number.isInteger(id) && id > 0,
      );
  }

  async findWorkItemsByTitle(title: string): Promise<AzureDevOpsWorkItem[]> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_find_work_items_by_title',
      { title },
    );

    const values = this.extractArray(result, [
      'work_items',
      'items',
      'matches',
    ]);

    return values.map((item) => this.toWorkItem(item));
  }

  async getWorkItemById(id: number): Promise<AzureDevOpsWorkItem | null> {
    try {
      const result = await this.mcpService.callTool<unknown>(
        'azure_get_work_item',
        { work_item_id: id },
      );

      const response = this.asRecord(result);

      if (!response) {
        throw new BadGatewayException(
          'Invalid response from Azure DevOps MCP.',
        );
      }

      if (response.success === false) {
        throw new BadGatewayException(
          String(response.message ?? 'Unable to retrieve work item.'),
        );
      }

      return this.toWorkItem(response);
    } catch (error) {
      if (error instanceof Error && /404|not found/i.test(error.message)) {
        return null;
      }

      throw error;
    }
  }

  async getWorkItemTypeStates(workItemType: string): Promise<string[]> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_get_work_item_types',
      {},
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException('Invalid response from Azure DevOps MCP.');
    }

    if (response.success === false) {
      throw new BadGatewayException(
        String(response.message ?? 'Unable to retrieve work item types.'),
      );
    }

    const workItemTypes = Array.isArray(response.work_item_types)
      ? response.work_item_types
      : [];

    const matchingType = workItemTypes
      .map((item) => this.asRecord(item))
      .find(
        (item) =>
          String(item?.name ?? '').toLowerCase() === workItemType.toLowerCase(),
      );

    if (!matchingType) {
      throw new NotFoundException(
        `Work item type "${workItemType}" was not found in Azure DevOps.`,
      );
    }

    const states = Array.isArray(matchingType.states)
      ? matchingType.states
      : [];

    return states
      .map((state) => this.asRecord(state)?.name)
      .filter((name): name is string => typeof name === 'string');
  }

  async searchUsers(query: string): Promise<AzureDevOpsUser[]> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_search_users',
      { query },
    );

    const values = this.extractArray(result, ['users', 'items', 'matches']);

    return values.map((value) => {
      const user = this.asRecord(value);

      if (!user) {
        throw new BadGatewayException(
          'Invalid user response from Azure DevOps MCP.',
        );
      }

      const displayName = user.displayName ?? user.display_name ?? user.name;

      const email = user.email ?? user.mailAddress ?? user.principalName;

      if (typeof displayName !== 'string' || typeof email !== 'string') {
        throw new BadGatewayException(
          'Azure DevOps MCP returned a user without a display name or email.',
        );
      }

      return {
        displayName,
        email,
      };
    });
  }

  async listUsers(): Promise<AzureDevOpsUser[]> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_list_users',
      {},
    );

    const values = this.extractArray(result, ['users', 'items']);

    return values.map((value) => {
      const user = this.asRecord(value);

      if (!user) {
        throw new BadGatewayException(
          'Invalid user response from Azure DevOps MCP.',
        );
      }

      const displayName = user.displayName ?? user.display_name ?? user.name;

      const email = user.email ?? user.mailAddress ?? user.principalName;

      if (typeof displayName !== 'string' || typeof email !== 'string') {
        throw new BadGatewayException(
          'Azure DevOps MCP returned a user without a display name or email.',
        );
      }

      return {
        displayName,
        email,
      };
    });
  }
  async createWorkItem(
    input: CreateAzureDevOpsWorkItemInput,
  ): Promise<AzureDevOpsWorkItem> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_create_work_item',
      {
        work_item_type: input.type,
        title: input.title,
        description: input.description,
        acceptance_criteria: input.acceptanceCriteria,
        assigned_to: input.assignedTo,
        parent_work_item_id: input.parentId,
        tags: input.tags,
        priority: input.priority,
      },
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Invalid create response from Azure DevOps MCP.',
      );
    }

    this.throwIfFailed(response);

    return this.toWorkItem(response);
  }

  async updateWorkItem(
    id: number,
    input: UpdateAzureDevOpsWorkItemInput,
  ): Promise<AzureDevOpsWorkItem> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_update_work_item',
      {
        work_item_id: id,
        title: input.title,
        description: input.description,
        acceptance_criteria: input.acceptanceCriteria,
        state: input.state,
        assigned_to: input.assignedTo,
        priority: input.priority,
      },
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Invalid update response from Azure DevOps MCP.',
      );
    }

    this.throwIfFailed(response);

    return this.toWorkItem(response);
  }

  async deleteWorkItem(id: number, confirm: boolean): Promise<void> {
    if (!Number.isInteger(id) || id <= 0) {
      throw new BadRequestException('Invalid work item ID.');
    }

    if (confirm !== true) {
      throw new BadRequestException(
        'Deletion requires explicit human confirmation.',
      );
    }

    const result = await this.mcpService.callTool<unknown>(
      'azure_delete_work_item',
      {
        work_item_id: id,
        confirm: true,
      },
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Invalid delete response from Azure DevOps MCP.',
      );
    }

    this.throwIfFailed(response);

    if (response.success !== true || response.deleted_count !== 1) {
      throw new BadGatewayException(
        'Azure DevOps MCP did not confirm successful deletion.',
      );
    }
  }

  async bulkDeleteWorkItems(
    ids: number[],
    confirm: boolean,
  ): Promise<BulkDeleteAzureDevOpsWorkItemsResult> {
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

    const result = await this.mcpService.callTool<unknown>(
      'azure_bulk_delete_work_items',
      {
        work_item_ids: ids,
        confirm: true,
      },
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Invalid bulk-delete response from Azure DevOps MCP.',
      );
    }

    if (
      response.operation !== 'bulk_delete' ||
      typeof response.success !== 'boolean' ||
      typeof response.requested_count !== 'number' ||
      typeof response.deleted_count !== 'number' ||
      typeof response.failed_count !== 'number' ||
      !Array.isArray(response.results)
    ) {
      throw new BadGatewayException(
        'Azure DevOps MCP returned an incomplete bulk-delete response.',
      );
    }

    return response as unknown as BulkDeleteAzureDevOpsWorkItemsResult;
  }

  async searchWorkItems(filters: WorkItemFilters = {}) {
    const result = await this.mcpService.callTool<unknown>(
      'azure_search_work_items',
      {
        ...(filters.type ? { work_item_type: filters.type } : {}),
        ...(filters.state ? { state: filters.state } : {}),
        ...(filters.assignedTo ? { assigned_to: filters.assignedTo } : {}),
        ...(filters.priority !== undefined
          ? { priority: filters.priority }
          : {}),
        ...(filters.is_assigned !== undefined
          ? { is_assigned: filters.is_assigned }
          : {}),
        ...(filters.page !== undefined ? { page: filters.page } : {}),
        ...(filters.pageSize !== undefined
          ? { page_size: filters.pageSize }
          : {}),
        ...(filters.sortBy ? { sort_by: filters.sortBy } : {}),
        ...(filters.sortOrder ? { sort_order: filters.sortOrder } : {}),
      },
    );

    const response = this.asRecord(result);

    if (!response) {
      throw new BadGatewayException(
        'Invalid response from Azure DevOps MCP search.',
      );
    }

    this.throwIfFailed(response);

    if (!Array.isArray(response.items)) {
      throw new BadGatewayException(
        'Azure DevOps MCP returned an invalid work-item list.',
      );
    }

    return {
      items: response.items.map((item, index) => {
        const record = this.asRecord(item);
        const raw = record?.work_item
          ? this.asRecord(record.work_item)
          : record;

        console.log(
          `[MCP Search] Item ${index}:`,
          JSON.stringify({
            keys: record ? Object.keys(record) : [],
            id: raw?.id,
            idType: typeof raw?.id,
            url: raw?.url,
            hasFields: !!raw?.fields,
            hasRelations: Array.isArray(raw?.relations),
          }),
        );

        return this.toWorkItem(item);
      }),
      totalRecords: Number(response.total ?? 0),
      page: Number(response.page ?? 1),
      pageSize: Number(response.page_size ?? 20),
    };
  }

  async getWorkItemCounts(): Promise<{
    total: number;
    active: number;
    newItems: number;
    completed: number;
  }> {
    const result = await this.mcpService.callTool<unknown>(
      'azure_get_work_item_counts',
      {},
    );

    const response = this.asRecord(result);

    if (!response || response.success === false) {
      throw new BadGatewayException(
        String(response?.message ?? 'Unable to retrieve work-item counts.'),
      );
    }

    return {
      total: Number(response.total ?? 0),
      active: Number(response.active ?? 0),
      newItems: Number(response.newItems ?? 0),
      completed: Number(response.completed ?? 0),
    };
  }
}
