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
  constructor(private readonly config: ConfigService) {}

  private escapeWiqlValue(value: string): string {
    return value.replace(/'/g, "''");
  }

  async getWorkItems(
    filters: WorkItemFilters = {},
  ): Promise<AzureDevOpsWorkItemsPage> {
    this.validateFilterValue(filters.type, 'Work item type');
    this.validateFilterValue(filters.state, 'State');
    this.validateFilterValue(filters.assignedTo, 'Assigned to');

    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

     
    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
    };

    const page = Math.max(1, Number(filters.page) || 1);
    const pageSize = Math.min(200, Math.max(1, Number(filters.pageSize) || 10));

    const offset = (page - 1) * pageSize;

    const sortOrder = filters.sortOrder === 'ASC' ? 'ASC' : 'DESC';

    const conditions: string[] = ['[System.TeamProject] = @project'];

    if (
      filters.priority !== undefined &&
      ![1, 2, 3, 4].includes(filters.priority)
    ) {
      throw new BadRequestException('Priority must be between 1 and 4.');
    }

    if (filters.type) {
      conditions.push(
        `[System.WorkItemType] = '${this.escapeWiqlValue(filters.type)}'`,
      );
    }

    if (filters.state) {
      conditions.push(
        `[System.State] = '${this.escapeWiqlValue(filters.state)}'`,
      );
    }

    if (filters.assignedTo) {
      conditions.push(
        `[System.AssignedTo] = '${this.escapeWiqlValue(filters.assignedTo)}'`,
      );
    }

    if (filters.priority !== undefined) {
      conditions.push(`[Microsoft.VSTS.Common.Priority] = ${filters.priority}`);
    }

    if (filters.is_assigned === true) {
      conditions.push("[System.AssignedTo] <> ''");
    }

    if (filters.is_assigned === false) {
      conditions.push("[System.AssignedTo] = ''");
    }

    if (filters.is_assigned === false && filters.assignedTo) {
      throw new BadRequestException(
        'Cannot filter by a specific assignee when is_assigned is false.',
      );
    }

    const queryParams = new URLSearchParams({
      $top: '20000',
      'api-version': apiVersion,
    });

    const queryUrl = `${baseUrl}/_apis/wit/wiql?${queryParams.toString()}`;

    const queryResult = await this.requestJson<WiqlQueryResponse>(
      queryUrl,
      headers,
      {
        method: 'POST',
        body: JSON.stringify({
          query: `
          SELECT [System.Id]
          FROM WorkItems
          WHERE ${conditions.join(' AND ')}
          ORDER BY [System.Id] ${sortOrder}
        `,
        }),
      },
    );

    const allIds = [
      ...new Set(
        (queryResult.workItems ?? [])
          .map((item) => item.id)
          .filter((id) => Number.isInteger(id) && id > 0),
      ),
    ];

    const totalRecords = allIds.length;

    const pageIds = allIds.slice(offset, offset + pageSize);

    if (pageIds.length === 0) {
      return {
        items: [],
        totalRecords,
        page,
        pageSize,
      };
    }

    const itemParams = new URLSearchParams({
      ids: pageIds.join(','),
      $expand: 'relations',
      'api-version': apiVersion,
    });

    const itemsUrl = `${baseUrl}/_apis/wit/workitems?${itemParams.toString()}`;
     
    const response = await this.requestJson<WorkItemsResponse>(
      itemsUrl,
      headers,
      { method: 'GET' },
    );

    const itemsById = new Map(
      (response.value ?? []).map((item) => [item.id, item]),
    );

    const items = pageIds
      .map((id) => itemsById.get(id))
      .filter((item): item is AzureDevOpsWorkItem => item !== undefined);

    return {
      items,
      totalRecords,
      page,
      pageSize,
    };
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

  private getOrganizationName(): string {
    const configured = this.getRequiredConfig('AZURE_DEVOPS_ORG');

    if (/^https?:\/\//i.test(configured)) {
      const url = new URL(configured);

      if (url.hostname !== 'dev.azure.com') {
        throw new InternalServerErrorException(
          'Invalid Azure DevOps organization URL.',
        );
      }

      const organization = url.pathname.split('/').filter(Boolean)[0];

      if (!organization) {
        throw new InternalServerErrorException(
          'Azure DevOps organization is missing.',
        );
      }

      return decodeURIComponent(organization);
    }

    return configured.replace(/\/+$/, '');
  }
  private async requestJson<T>(
    url: string,
    headers: Record<string, string>,
    init: RequestInit,
  ): Promise<T> {
    let response: Response;

    // Step 1: Send the request to Azure DevOps.
    try {
      response = await fetch(url, {
        ...init,
        headers,
      });
    } catch (error: unknown) {
      this.logger.error(
        `Could not reach Azure DevOps: ${
          error instanceof Error ? error.message : 'Unknown network error'
        }`,
      );

      throw new BadGatewayException(
        'Unable to reach Azure DevOps. Check network connectivity.',
      );
    }

    // Step 2: Read the response body ONLY ONCE.
    const responseBody = await response.text();

    // Step 3: Handle unsuccessful responses.
    if (!response.ok) {
      if (response.status === 404) {
        this.logger.debug(`Azure DevOps returned HTTP 404: ${responseBody}`);
      } else {
        this.logger.error(
          `Azure DevOps returned HTTP ${response.status}: ${responseBody}`,
        );
      }

      // Authentication and authorization errors.
      if (response.status === 401 || response.status === 403) {
        throw new BadGatewayException(
          'Azure DevOps rejected the request. Check the token, its scopes, ' +
            'and your organization/project access.',
        );
      }

      // Extract the Azure DevOps error message.
      let errorMessage = `Azure DevOps returned HTTP ${response.status}.`;

      try {
        const errorData = JSON.parse(responseBody);

        errorMessage =
          errorData.customProperties?.RuleValidationErrors?.[0]?.errorMessage ||
          errorData.customProperties?.ErrorMessage ||
          errorData.message ||
          errorMessage;
      } catch {
        // Retain the fallback error message.
      }

      // Preserve the existing HTTP exception mappings.
      if (response.status === 404) {
        throw new NotFoundException(errorMessage);
      }

      if (response.status === 400) {
        throw new BadRequestException(errorMessage);
      }

      throw new BadGatewayException(errorMessage);
    }

    // Step 4: Handle successful responses without a body (e.g. HTTP 204).
    if (!responseBody.trim()) {
      return undefined as T;
    }

    // Step 5: Parse the successful JSON response.
    try {
      return JSON.parse(responseBody) as T;
    } catch {
      this.logger.error('Azure DevOps returned an invalid JSON response.');

      throw new BadGatewayException(
        'Azure DevOps returned an invalid JSON response.',
      );
    }
  }

  async getUserDisplayNames(): Promise<Map<string, string>> {
    const users = await this.getGraphUsers();
    const displayNames = new Map<string, string>();

    for (const user of users) {
      const name = user.displayName?.trim();

      if (!name) continue;

      for (const identifier of [user.mailAddress, user.principalName]) {
        if (identifier?.trim()) {
          displayNames.set(identifier.trim().toLowerCase(), name);
        }
      }
    }

    return displayNames;
  }

  async searchUsers(
    name: string,
  ): Promise<{ displayName: string; email: string }[]> {
    const searchTerm = name.trim().toLowerCase();

    if (!searchTerm) {
      throw new BadRequestException('User name cannot be empty.');
    }

    const users = await this.getGraphUsers();

    return users
      .map((user) => {
        const email = (user.mailAddress || user.principalName || '').trim();

        const displayName = user.displayName?.trim() || email;

        return {
          displayName,
          email,
        };
      })
      .filter(
        (user) =>
          user.displayName.toLowerCase().includes(searchTerm) ||
          user.email.toLowerCase().includes(searchTerm),
      );
  }

  async createWorkItem(
    input: CreateAzureDevOpsWorkItemInput,
  ): Promise<AzureDevOpsWorkItem> {
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json-patch+json',
    };

    const patch: Array<{
      op: 'add';
      path: string;
      value: unknown;
    }> = [
      {
        op: 'add',
        path: '/fields/System.Title',
        value: input.title.trim(),
      },
    ];
    if (
      input.acceptanceCriteria?.trim() &&
      ['User Story', 'Bug'].includes(input.type)
    ) {
      patch.push({
        op: 'add',
        path: '/fields/Microsoft.VSTS.Common.AcceptanceCriteria',
        value: input.acceptanceCriteria,
      });
    }
    if (input.description) {
      patch.push({
        op: 'add',
        path: '/fields/System.Description',
        value: input.description,
      });
    }

    if (input.assignedTo) {
      patch.push({
        op: 'add',
        path: '/fields/System.AssignedTo',
        value: input.assignedTo,
      });
    }
    if (input.tags?.trim()) {
      patch.push({
        op: 'add',
        path: '/fields/System.Tags',
        value: input.tags.trim(),
      });
    }

    if (input.priority) {
      const priorityMap: Record<
        'Critical' | 'High' | 'Medium' | 'Low',
        number
      > = {
        Critical: 1,
        High: 2,
        Medium: 3,
        Low: 4,
      };

      patch.push({
        op: 'add',
        path: '/fields/Microsoft.VSTS.Common.Priority',
        value: priorityMap[input.priority],
      });
    }

    // Establish parent-child relationship when a parent is supplied.
    if (input.parentId) {
      patch.push({
        op: 'add',
        path: '/relations/-',
        value: {
          rel: 'System.LinkTypes.Hierarchy-Reverse',
          url: `${baseUrl}/_apis/wit/workItems/${input.parentId}`,
          attributes: {
            comment: 'Created from Azure DevOps AI Work Item Generator',
          },
        },
      });
    }

    const queryParams = new URLSearchParams({
      'api-version': apiVersion,
      $expand: 'relations',
    });

    const url =
      `${baseUrl}/_apis/wit/workitems/$${encodeURIComponent(input.type)}` +
      `?${queryParams.toString()}`;

    return this.requestJson<AzureDevOpsWorkItem>(url, headers, {
      method: 'POST',
      body: JSON.stringify(patch),
    });
  }
  async updateWorkItem(
    id: number,
    input: UpdateWorkItemDto,
  ): Promise<AzureDevOpsWorkItem> {
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const patch: Array<{
      op: 'add';
      path: string;
      value: unknown;
    }> = [];

    if (input.title !== undefined) {
      patch.push({
        op: 'add',
        path: '/fields/System.Title',
        value: input.title.trim(),
      });
    }

    if (input.acceptanceCriteria !== undefined) {
      patch.push({
        op: 'add',
        path: '/fields/Microsoft.VSTS.Common.AcceptanceCriteria',
        value: input.acceptanceCriteria,
      });
    }

    if (input.description !== undefined) {
      patch.push({
        op: 'add',
        path: '/fields/System.Description',
        value: input.description,
      });
    }

    if (input.state !== undefined) {
      patch.push({
        op: 'add',
        path: '/fields/System.State',
        value: input.state,
      });
    }

    if (input.assignedTo !== undefined) {
      patch.push({
        op: 'add',
        path: '/fields/System.AssignedTo',
        value: input.assignedTo,
      });
    }

    if (input.priority !== undefined) {
      const priorityMap: Record<
        'Critical' | 'High' | 'Medium' | 'Low',
        number
      > = {
        Critical: 1,
        High: 2,
        Medium: 3,
        Low: 4,
      };
      patch.push({
        op: 'add',
        path: '/fields/Microsoft.VSTS.Common.Priority',
        value: priorityMap[input.priority],
      });
    }

    if (patch.length === 0) {
      throw new BadRequestException('No fields provided for update.');
    }

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const params = new URLSearchParams({
      'api-version': apiVersion,
      $expand: 'relations',
    });

    const url = `${baseUrl}/_apis/wit/workitems/${id}?${params.toString()}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json-patch+json',
    };

    return this.requestJson<AzureDevOpsWorkItem>(url, headers, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
  }

  private async getWorkItemsByIds(
    ids: number[],
    baseUrl: string,
    headers: Record<string, string>,
    apiVersion: string,
  ): Promise<AzureDevOpsWorkItem[]> {
    if (ids.length === 0) {
      return [];
    }

    const params = new URLSearchParams({
      ids: ids.join(','),
      $expand: 'relations',
      'api-version': apiVersion,
    });
    const url = `${baseUrl}/_apis/wit/workitems?${params.toString()}`;

    const response = await this.requestJson<WorkItemsResponse>(url, headers, {
      method: 'GET',
    });

    return response.value ?? [];
  }

  private escapeWiql(value: string): string {
    return value.replace(/'/g, "''");
  }

  async deleteWorkItem(id: number): Promise<void> {
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const params = new URLSearchParams({
      'api-version': apiVersion,
    });

    const url = `${baseUrl}/_apis/wit/workitems/${id}?${params.toString()}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
    };

    await this.requestJson<void>(url, headers, { method: 'DELETE' });
  }

  async findWorkItemIdsByTag(
    tag: string,
    workItemType = 'Epic',
  ): Promise<number[]> {
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
    };

    const escapedTag = this.escapeWiql(tag);
    const escapedType = this.escapeWiql(workItemType);

    const wiql = `
    SELECT [System.Id]
    FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] = '${escapedType}'
      AND [System.Tags] CONTAINS '${escapedTag}'
    ORDER BY [System.Id] DESC
  `;

    const params = new URLSearchParams({
      'api-version': apiVersion,
    });

    const url = `${baseUrl}/_apis/wit/wiql?${params.toString()}`;

    const result = await this.requestJson<WiqlQueryResponse>(url, headers, {
      method: 'POST',
      body: JSON.stringify({ query: wiql }),
    });

    return (result.workItems ?? []).map((item) => item.id);
  }

  private async getGraphUsers(): Promise<AzureDevOpsGraphUser[]> {
    const organization = this.getOrganizationName();
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const url = new URL(
      `https://vssps.dev.azure.com/${encodeURIComponent(organization)}` +
        '/_apis/graph/users',
    );

    url.searchParams.set('api-version', '7.1-preview.1');

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
    };

    const response = await this.requestJson<GraphUsersResponse>(
      url.toString(),
      headers,
      { method: 'GET' },
    );

    return response.value ?? [];
  }

  async findUsersByDisplayName(
    displayName: string,
  ): Promise<AzureDevOpsGraphUser[]> {
    const users = await this.getGraphUsers();
    const searchName = displayName.trim().toLowerCase();

    return users.filter(
      (user) => user.displayName?.trim().toLowerCase() === searchName,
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

    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const url =
      `${baseUrl}/_apis/wit/workitems/${id}?` +
      new URLSearchParams({
        $expand: 'relations',
        'api-version': apiVersion,
      }).toString();

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
    };

    try {
      const item = await this.requestJson<AzureDevOpsWorkItem>(url, headers, {
        method: 'GET',
      });

      console.log('Azure DevOps project:', item.fields?.['System.TeamProject']);

      return item;
    } catch (error) {
      if (error instanceof NotFoundException) {
        return null;
      }

      const err = error as Error;

      this.logger.error(`Azure DevOps request failed: ${err.message}`);

      throw new BadGatewayException('Unable to reach Azure DevOps');
    }
  }

  async getWorkItemTypeStates(workItemType: string): Promise<string[]> {
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const url =
      `${baseUrl}/_apis/wit/workitemtypes/` +
      `${encodeURIComponent(workItemType)}/states?` +
      new URLSearchParams({
        'api-version': apiVersion,
      }).toString();

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
    };

    const response = await this.requestJson<{
      value: Array<{
        name: string;
        category: string;
      }>;
    }>(url, headers, {
      method: 'GET',
    });

    return response.value.map((state) => state.name);
  }
  async findWorkItemsByTitle(title: string): Promise<AzureDevOpsWorkItem[]> {
    const searchTitle = title.trim();

    if (!searchTitle) {
      throw new BadRequestException('Parent title cannot be empty.');
    }

    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');

    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
    };

    const wiql = `
    SELECT [System.Id]
    FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.Title] = '${this.escapeWiql(searchTitle)}'
    ORDER BY [System.Id] DESC
  `;

    const queryUrl =
      `${baseUrl}/_apis/wit/wiql?` +
      new URLSearchParams({
        'api-version': apiVersion,
      }).toString();

    const result = await this.requestJson<WiqlQueryResponse>(
      queryUrl,
      headers,
      {
        method: 'POST',
        body: JSON.stringify({ query: wiql }),
      },
    );

    const ids = (result.workItems ?? [])
      .map((item) => item.id)
      .filter((id) => Number.isInteger(id) && id > 0);

    return this.getWorkItemsByIds(ids, baseUrl, headers, apiVersion);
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
    const organization = this.getOrganizationName();
    const project = this.getRequiredConfig('AZURE_DEVOPS_PROJECT');
    const token = this.getRequiredConfig('AZURE_DEVOPS_PAT');
    this.logger.log(
      `Azure DevOps PAT loaded successfully. Token length: ${token.length}`,
    );
    const apiVersion =
      this.config.get<string>('AZURE_DEVOPS_API_VERSION') || '7.1';

    const baseUrl =
      `https://dev.azure.com/${encodeURIComponent(organization)}` +
      `/${encodeURIComponent(project)}`;

    const headers = {
      Authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
    };

    const queryUrl =
      `${baseUrl}/_apis/wit/wiql?` +
      new URLSearchParams({
        'api-version': apiVersion,
      }).toString();

    const getCount = async (state?: string): Promise<number> => {
      const conditions = ['[System.TeamProject] = @project'];

      if (state) {
        conditions.push(`[System.State] = '${this.escapeWiqlValue(state)}'`);
      }

      const result = await this.requestJson<WiqlQueryResponse>(
        queryUrl,
        headers,
        {
          method: 'POST',
          body: JSON.stringify({
            query: `
            SELECT [System.Id]
            FROM WorkItems
            WHERE ${conditions.join(' AND ')}
          `,
          }),
        },
      );

      return result.workItems?.length ?? 0;
    };

    const [total, active, newItems, resolved, closed] = await Promise.all([
      getCount(),
      getCount('Active'),
      getCount('New'),
      getCount('Resolved'),
      getCount('Closed'),
    ]);

    return {
      total,
      active,
      newItems,
      completed: resolved + closed,
    };
  }
}
