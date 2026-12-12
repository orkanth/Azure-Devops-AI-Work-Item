import { createHash } from 'crypto';
import {
  BadRequestException,
  Injectable,
  InternalServerErrorException,
} from '@nestjs/common';
import {
  AzureDevOpsService,
  AzureDevOpsWorkItem,
  WorkItemFilters,
} from '../azure-devops/azure-devops.service';
import { CreateWorkItemDto } from './dto/create-work-item.dto';
import { UpdateWorkItemDto } from './dto/update-work-item.dto';
import { DeleteWorkItemDto } from './dto/delete-work-item.dto';
import { PublishEpicDto } from './dto/publish-work-items.dto';
import { NotFoundException } from '@nestjs/common';
import { CreateAzureDevOpsWorkItemInput } from '../azure-devops/azure-devops.service';
import {
  GeneratedWorkItemDto,
  PublishGeneratedWorkItemsDto,
} from './dto/publish-generated-work-items.dto';
import { AzureDevOpsMcpAdapter } from '../azure-devops-mcp-adapter/azure-devops-mcp-adapter.service';
import { BulkDeleteWorkItemsDto } from './dto/bulk-delete-work-items.dto';
export interface WorkItemResponse {
  id: number;
  title: string;
  type: string;
  state: string;
  assignedToEmail?: string;
  assignedTo: string;
  acceptanceCriteria?: string;
  description?: string;
  priority: 'Critical' | 'High' | 'Medium' | 'Low';
  updatedAt: string;
  parentId?: number;
  url: string;
}

@Injectable()
export class WorkItemsService {
  private readonly allowedChildren: Record<string, string[]> = {
    Epic: ['Feature', 'User Story', 'Task', 'Bug'],
    Feature: ['User Story', 'Task', 'Bug'],
    'User Story': ['Task', 'Bug'],
    Task: [],
    Bug: [],
  };

  private readonly allowedParents: Record<string, string[]> = {
    Epic: [],
    Feature: ['Epic'],
    'User Story': ['Epic', 'Feature'],
    Task: ['Epic', 'Feature', 'User Story'],
    Bug: ['Epic', 'Feature', 'User Story'],
  };

  constructor(
    private readonly azureDevOpsService: AzureDevOpsService,
    private readonly azureDevOpsMcpAdapter: AzureDevOpsMcpAdapter,
  ) {}

  async findAll(filters: WorkItemFilters = {}) {
    const result = await this.azureDevOpsMcpAdapter.searchWorkItems(filters);

    const items = result.items.map((item) =>
      this.mapWorkItem(item, new Map<string, string>()),
    );

    return {
      items,
      total: result.totalRecords,
      page: result.page,
      pageSize: result.pageSize,
    };
  }
  private mapWorkItem(
    item: AzureDevOpsWorkItem,
    displayNames: Map<string, string>,
  ): WorkItemResponse {
    const fields = item.fields ?? {};
    const parentRelation = item.relations?.find(
      (relation) => relation.rel === 'System.LinkTypes.Hierarchy-Reverse',
    );

    const parentMatch = parentRelation?.url.match(/\/workItems\/(\d+)\/?$/i);

    const assignedToValue = fields['System.AssignedTo'];

    let assignee = 'Unassigned';
    let assigneeEmail: string | undefined;

    if (typeof assignedToValue === 'string') {
      const value = assignedToValue.trim();

      const nameMatch = value.match(/^(.+?)\s*<([^>]+)>$/);

      const matchedName = nameMatch?.[1]?.trim();
      const matchedEmail = nameMatch?.[2]?.trim();

      if (matchedName) {
        assignee = matchedName;
      } else {
        assignee =
          displayNames.get(value.toLowerCase()) || value || 'Unassigned';
      }

      if (matchedEmail) {
        assigneeEmail = matchedEmail;
      } else if (value.includes('@')) {
        assigneeEmail = value;
      }
    } else if (assignedToValue && typeof assignedToValue === 'object') {
      const identity = assignedToValue as Record<string, unknown>;

      const displayName = identity['displayName'];
      const mailAddress = identity['mailAddress'];
      const uniqueName = identity['uniqueName'];

      if (typeof displayName === 'string' && displayName.trim()) {
        assignee = displayName.trim();
      }

      if (typeof mailAddress === 'string' && mailAddress.trim()) {
        assigneeEmail = mailAddress.trim();
      } else if (typeof uniqueName === 'string' && uniqueName.includes('@')) {
        assigneeEmail = uniqueName.trim();
      }
    }

    const rawPriority = Number(fields['Microsoft.VSTS.Common.Priority']);

    const priorityMap: Record<number, WorkItemResponse['priority']> = {
      1: 'Critical',
      2: 'High',
      3: 'Medium',
      4: 'Low',
    };

    const priority: WorkItemResponse['priority'] =
      priorityMap[rawPriority] ?? 'Medium';

    const configuredOrg = process.env.AZURE_DEVOPS_ORG ?? '';

    const organization = /^https?:\/\//i.test(configuredOrg)
      ? new URL(configuredOrg).pathname.split('/').filter(Boolean)[0]
      : configuredOrg.trim().replace(/\/+$/, '');

    const project = process.env.AZURE_DEVOPS_PROJECT?.trim() ?? '';

    if (!organization || !project) {
      throw new InternalServerErrorException(
        'Azure DevOps organization or project configuration is missing.',
      );
    }

    return {
      id: item.id,
      title: this.getString(fields['System.Title'], `Item ${item.id}`),
      type: this.getString(fields['System.WorkItemType'], 'Task'),
      state: this.getString(fields['System.State'], 'New'),
      assignedTo: assignee,
      ...(assigneeEmail ? { assignedToEmail: assigneeEmail } : {}),
      description: this.getString(fields['System.Description'], ''),
      acceptanceCriteria: this.getString(
        fields['Microsoft.VSTS.Common.AcceptanceCriteria'],
        '',
      ),
      priority,
      updatedAt: this.getString(fields['System.ChangedDate'], ''),
      ...(parentMatch ? { parentId: Number(parentMatch[1]) } : {}),

      url:
        `https://dev.azure.com/${encodeURIComponent(organization)}` +
        `/${encodeURIComponent(project)}/_workitems/edit/${item.id}`,
    };
  }

  private getString(value: unknown, fallback: string): string {
    return typeof value === 'string' && value.length > 0 ? value : fallback;
  }

  async create(dto: CreateWorkItemDto): Promise<WorkItemResponse> {
    const createdItem = await this.azureDevOpsMcpAdapter.createWorkItem({
      type: dto.type,
      title: dto.title,
      description: dto.description,
      acceptanceCriteria: dto.acceptanceCriteria,
      assignedTo: dto.assignedTo,
      parentId: dto.parentId,
      priority: dto.priority,
    });

    return this.mapWorkItem(createdItem, new Map<string, string>());
  }

  private mapPriorityToNumber(
    priority?: CreateWorkItemDto['priority'],
  ): number | undefined {
    if (!priority) return undefined;

    const priorityMap = {
      Critical: 1,
      High: 2,
      Medium: 3,
      Low: 4,
    };

    return priorityMap[priority];
  }

  async update(id: number, dto: UpdateWorkItemDto): Promise<WorkItemResponse> {
    // Validate state only when the request includes a state change.
    if (dto.state !== undefined) {
      const existingItem = await this.azureDevOpsMcpAdapter.getWorkItemById(id);

      if (!existingItem) {
        throw new NotFoundException(`Work item ${id} not found.`);
      }

      // Identify the existing work-item type.
      const workItemType = existingItem.fields['System.WorkItemType'];

      if (typeof workItemType !== 'string' || !workItemType.trim()) {
        throw new BadRequestException(
          `Unable to determine the type of work item ${id}.`,
        );
      }

      // Retrieve allowed states through MCP.
      const allowedStates =
        await this.azureDevOpsService.getWorkItemTypeStates(workItemType);

      const requestedState = dto.state.trim();

      // Match case-insensitively.
      const matchedState = allowedStates.find(
        (state) => state.toLowerCase() === requestedState.toLowerCase(),
      );

      if (!matchedState) {
        throw new BadRequestException(
          `State '${requestedState}' is invalid for ${workItemType}. ` +
            `Allowed states: ${allowedStates.join(', ')}.`,
        );
      }

      dto = {
        ...dto,
        state: matchedState,
      };
    }

    // Execute the existing update through MCP.
    const updatedItem = await this.azureDevOpsService.updateWorkItem(id, dto);

    const displayNames = await this.azureDevOpsService
      .getUserDisplayNames()
      .catch(() => new Map<string, string>());

    return this.mapWorkItem(updatedItem, displayNames);
  }

  async assign(id: number, assignedTo: string): Promise<WorkItemResponse> {
    return this.update(id, { assignedTo });
  }

  async delete(
    id: number,
    dto: DeleteWorkItemDto,
  ): Promise<{ id: number; deleted: boolean; message: string }> {
    if (!dto.confirm) {
      throw new BadRequestException('Explicit confirmation is required.');
    }

    await this.azureDevOpsService.deleteWorkItem(id, dto.confirm);

    return {
      id,
      deleted: true,
      message: `Work item #${id} moved to Azure DevOps Recycle Bin.`,
    };
  }

  async bulkDelete(dto: BulkDeleteWorkItemsDto) {
    if (dto.confirm !== true) {
      throw new BadRequestException(
        'Explicit confirmation is required for all work items.',
      );
    }

    return this.azureDevOpsService.bulkDeleteWorkItems(
      dto.workItemIds,
      dto.confirm,
    );
  }

  async publish(dto: PublishEpicDto) {
    const publishTag = `DevFlowPublish-${dto.publishId}`;

    // Check whether this proposal has already created an Epic.
    const existingEpicIds =
      await this.azureDevOpsMcpAdapter.findWorkItemIdsByTag(publishTag, 'Epic');

    if (existingEpicIds.length > 0) {
      return {
        success: false,
        status: 'already-published',
        message:
          'This proposal has already created an Epic. ' +
          'No new work items were created.',
        existingEpicId: existingEpicIds[0],
        created: [],
        errors: [],
      };
    }
    const created: Array<{
      id: number;
      type: string;
      title: string;
      parentId?: number;
      url: string;
    }> = [];

    const errors: Array<{
      type: string;
      title: string;
      message: string;
    }> = [];

    const createItem = async (
      input: CreateAzureDevOpsWorkItemInput,
      itemTag: string,
    ): Promise<number | null> => {
      try {
        // Check whether this exact hierarchy item already exists.
        const existingIds =
          await this.azureDevOpsMcpAdapter.findWorkItemIdsByTag(
            itemTag,
            input.type,
          );

        const existingId = existingIds[0];

        if (existingId !== undefined) {
          return existingId;
        }
        const item = await this.azureDevOpsMcpAdapter.createWorkItem({
          ...input,
          tags: itemTag,
        });

        created.push({
          id: item.id,
          type: input.type,
          title: input.title,
          ...(input.parentId ? { parentId: input.parentId } : {}),
          url: item.url,
        });

        return item.id;
      } catch (error: unknown) {
        errors.push({
          type: input.type,
          title: input.title,
          message:
            error instanceof Error
              ? error.message
              : 'Unknown Azure DevOps error',
        });

        return null;
      }
    };

    // 1. Create the Epic.
    const epicId = await createItem(
      {
        type: 'Epic',
        title: dto.title,
        description: dto.description,
      },
      publishTag,
    );

    // Without an Epic, the hierarchy cannot be created.
    if (epicId === null) {
      return {
        success: false,
        status: 'failed',
        message: 'The Epic could not be created.',
        created,
        errors,
      };
    }

    // 2. Create Features under the Epic.
    for (const [featureIndex, feature] of dto.features.entries()) {
      const featureId = await createItem(
        {
          type: 'Feature',
          title: feature.title,
          description: feature.description,
          parentId: epicId,
        },
        `${publishTag}-Feature-${featureIndex}`,
      );

      if (featureId === null) continue;

      for (const [storyIndex, story] of feature.user_stories.entries()) {
        const storyId = await createItem(
          {
            type: 'User Story',
            title: story.title,
            description: story.description,
            acceptanceCriteria: story.acceptance_criteria.join('\n'),
            parentId: featureId,
          },
          `${publishTag}-Feature-${featureIndex}-Story-${storyIndex}`,
        );

        if (storyId === null) continue;

        for (const [taskIndex, task] of story.tasks.entries()) {
          await createItem(
            {
              type: 'Task',
              title: task.title,
              description: task.description,
              parentId: storyId,
            },
            `${publishTag}-Feature-${featureIndex}-Story-${storyIndex}-Task-${taskIndex}`,
          );
        }
      }
    }

    const success = errors.length === 0;

    return {
      success,
      status: success ? 'completed' : created.length > 0 ? 'partial' : 'failed',
      message: success
        ? 'All work items were published successfully.'
        : 'Publishing finished with errors. Review the results before retrying.',
      created,
      errors,
    };
  }

  async findOne(id: number): Promise<WorkItemResponse> {
    const [item, displayNames] = await Promise.all([
      this.azureDevOpsMcpAdapter.getWorkItemById(id),
      this.azureDevOpsService.getUserDisplayNames(),
    ]);

    if (!item) {
      throw new NotFoundException(`Work item ${id} not found`);
    }

    return this.mapWorkItem(item, displayNames);
  }

  private validateGeneratedHierarchy(
    item: GeneratedWorkItemDto,
    expectedParentType?: string,
  ): void {
    if (
      expectedParentType &&
      !this.allowedChildren[expectedParentType]?.includes(item.type)
    ) {
      throw new BadRequestException(
        `${item.type} cannot be created under ${expectedParentType}.`,
      );
    }

    for (const child of item.children ?? []) {
      this.validateGeneratedHierarchy(child, item.type);
    }
  }

  private async resolveGeneratedParent(
    reference?: string | null,
  ): Promise<AzureDevOpsWorkItem | undefined> {
    if (!reference?.trim()) {
      return undefined;
    }

    const value = reference.trim();

    let matches: AzureDevOpsWorkItem[];

    if (value.startsWith('#')) {
      const id = Number(value.slice(1));

      if (!Number.isInteger(id) || id <= 0) {
        throw new BadRequestException('Invalid parent work item ID.');
      }

      const item = await this.azureDevOpsMcpAdapter.getWorkItemById(id);
      matches = item ? [item] : [];
    } else {
      matches = await this.azureDevOpsMcpAdapter.findWorkItemsByTitle(value);
    }

    if (matches.length === 0) {
      throw new NotFoundException(
        `Parent work item "${value}" was not found in the configured project.`,
      );
    }

    if (matches.length > 1) {
      throw new BadRequestException(
        `Multiple work items match "${value}". Please specify the parent by ID.`,
      );
    }

    const parent = matches[0];

    if (!parent) {
      throw new NotFoundException(`Parent work item "${value}" was not found.`);
    }

    this.validateWorkItemProject(parent);

    return parent;
  }

  async publishGenerated(dto: PublishGeneratedWorkItemsDto) {
    if (!dto.items.every((item) => item.type === dto.requested_type)) {
      throw new BadRequestException(
        'Every root item must match the requested work-item type.',
      );
    }

    // Validate the complete hierarchy before creating anything.
    for (const item of dto.items) {
      this.validateGeneratedHierarchy(item);

      if (dto.parent_reference && !this.allowedParents[item.type]?.length) {
        throw new BadRequestException(
          `${item.type} cannot have a parent work item.`,
        );
      }
    }

    const parent = await this.resolveGeneratedParent(dto.parent_reference);

    if (parent) {
      const parentType = String(parent.fields['System.WorkItemType'] ?? '');

      for (const item of dto.items) {
        if (!this.allowedParents[item.type]?.includes(parentType)) {
          throw new BadRequestException(
            `${item.type} cannot be created under ${parentType}.`,
          );
        }
      }
    }

    const publishTag = `DevFlowPublish-${dto.publishId}`;

    const created: Array<{
      id: number;
      type: string;
      title: string;
      parentId?: number;
      url: string;
    }> = [];

    const reused: Array<{
      id: number;
      type: string;
      title: string;
    }> = [];

    const errors: Array<{
      type: string;
      title: string;
      message: string;
    }> = [];

    const createRecursively = async (
      item: GeneratedWorkItemDto,
      parentId: number | undefined,
      itemTag: string,
      parentIdentity: string,
    ): Promise<number | null> => {
      try {
        // Check using a stable identity that survives new publishing requests.
        const identityTag = this.getGeneratedIdentityTag(item, parentIdentity);

        let existingIds = await this.azureDevOpsMcpAdapter.findWorkItemIdsByTag(
          identityTag,
          item.type,
        );

        // Compatibility fallback for work items created before identity tags existed.
        if (existingIds.length === 0) {
          const titleMatches =
            await this.azureDevOpsMcpAdapter.findWorkItemsByTitle(item.title);

          const matchingItems = titleMatches.filter((candidate) => {
            const candidateType = String(
              candidate.fields['System.WorkItemType'] ?? '',
            );

            return candidateType === item.type;
          });

          // Reuse the oldest exact match as the canonical legacy item.
          existingIds = matchingItems
            .map((candidate) => candidate.id)
            .filter((id) => Number.isInteger(id) && id > 0)
            .sort((a, b) => a - b);
        }

        const existingId = existingIds[0];

        if (existingId !== undefined) {
          const existingItem =
            await this.azureDevOpsMcpAdapter.getWorkItemById(existingId);

          if (!existingItem) {
            throw new NotFoundException(
              `Existing work item ${existingId} was not found.`,
            );
          }

          this.validateWorkItemProject(existingItem);

          const existingType = String(
            existingItem.fields['System.WorkItemType'] ?? '',
          );

          const existingTitle = String(
            existingItem.fields['System.Title'] ?? '',
          );

          if (existingType !== item.type || existingTitle !== item.title) {
            throw new BadRequestException(
              `Existing work item #${existingId} does not match the publishing proposal.`,
            );
          }

          const actualParentId = this.getParentIdFromWorkItem(existingItem);

          if (actualParentId !== parentId) {
            throw new BadRequestException(
              `Existing work item #${existingId} has a different parent relationship.`,
            );
          }

          reused.push({
            id: existingId,
            type: item.type,
            title: item.title,
          });

          // Continue processing children under the existing parent.
          await Promise.all(
            (item.children ?? []).map((child, index) =>
              createRecursively(
                child,
                existingId,
                `${itemTag}-Child-${index}`,
                identityTag,
              ),
            ),
          );

          return existingId;
        }

        // Resolve the requested assignee before creating the work item.
        const assignedTo = await this.resolveGeneratedAssignee(
          item.assigned_to,
        );

        // Create the current work item.
        const createdItem = await this.azureDevOpsMcpAdapter.createWorkItem({
          type: item.type,
          title: item.title,
          description: item.description,
          acceptanceCriteria: item.acceptance_criteria?.join('\n'),
          assignedTo,
          priority: item.priority,
          ...(parentId !== undefined ? { parentId } : {}),
          tags: `${itemTag};${identityTag}`,
        });
        created.push({
          id: createdItem.id,
          type: item.type,
          title: item.title,
          ...(parentId !== undefined ? { parentId } : {}),
          url: createdItem.url,
        });

        // Create children under the newly created parent.
        await Promise.all(
          (item.children ?? []).map((child, index) =>
            createRecursively(
              child,
              createdItem.id,
              `${itemTag}-Child-${index}`,
              identityTag,
            ),
          ),
        );
        return createdItem.id;
      } catch (error: unknown) {
        errors.push({
          type: item.type,
          title: item.title,
          message:
            error instanceof Error
              ? error.message
              : 'Unknown Azure DevOps error',
        });

        return null;
      }
    };
    // Publish independent root items concurrently.
    const rootParentIdentity = parent ? `azure-parent-${parent.id}` : 'root';

    await Promise.all(
      dto.items.map((item, index) =>
        createRecursively(
          item,
          parent?.id,
          `${publishTag}-Item-${index}`,
          rootParentIdentity,
        ),
      ),
    );

    // Determine the publishing result.
    const success = errors.length === 0;

    return {
      success,
      status: success
        ? 'completed'
        : created.length > 0 || reused.length > 0
          ? 'partial'
          : 'failed',
      message: success
        ? 'All work items were published successfully to Azure DevOps.'
        : 'Publishing completed with errors. Review the results.',
      requestedType: dto.requested_type,
      created,
      reused,
      errors,
      summary: {
        created: created.length,
        reused: reused.length,
        failed: errors.length,
      },
    };
  }
  private async resolveGeneratedAssignee(
    requestedAssignee?: string,
  ): Promise<string | undefined> {
    if (!requestedAssignee?.trim()) {
      return undefined;
    }

    const searchTerm = requestedAssignee.trim().toLowerCase();
    const matches =
      await this.azureDevOpsMcpAdapter.searchUsers(requestedAssignee);

    const exactMatches = matches.filter(
      (user) =>
        user.displayName.trim().toLowerCase() === searchTerm ||
        user.email.trim().toLowerCase() === searchTerm,
    );

    // Prefer an exact match. Otherwise, accept only a unique partial match.
    const candidates = exactMatches.length > 0 ? exactMatches : matches;

    if (candidates.length === 0) {
      throw new BadRequestException(
        `Assignee "${requestedAssignee}" was not found in Azure DevOps.`,
      );
    }

    if (candidates.length > 1) {
      throw new BadRequestException(
        `Assignee "${requestedAssignee}" is ambiguous. Please provide the full name or email address.`,
      );
    }

    const matchedUser = candidates[0];

    if (!matchedUser) {
      throw new BadRequestException(
        `Assignee "${requestedAssignee}" could not be resolved.`,
      );
    }

    const email = matchedUser.email.trim();

    if (!email) {
      throw new BadRequestException(
        `No email or identity was found for assignee "${requestedAssignee}".`,
      );
    }

    return email;
  }
  private getParentIdFromWorkItem(
    item: AzureDevOpsWorkItem,
  ): number | undefined {
    const relation = item.relations?.find(
      (relation) => relation.rel === 'System.LinkTypes.Hierarchy-Reverse',
    );

    if (!relation) {
      return undefined;
    }

    const segments = new URL(relation.url).pathname.split('/');
    const id = Number(segments[segments.length - 1]);

    return Number.isInteger(id) && id > 0 ? id : undefined;
  }

  private getGeneratedIdentityTag(
    item: GeneratedWorkItemDto,
    parentIdentity: string,
  ): string {
    const normalizedTitle = item.title
      .trim()
      .replace(/\s+/g, ' ')
      .toLowerCase();

    const identity = [
      item.type.toLowerCase(),
      normalizedTitle,
      parentIdentity,
    ].join('|');

    const hash = createHash('sha256')
      .update(identity)
      .digest('hex')
      .slice(0, 24);

    return `DevFlowIdentity-${hash}`;
  }

  private validateWorkItemProject(workItem: AzureDevOpsWorkItem): void {
    const configuredProject = this.azureDevOpsService.getConfiguredProject();

    const actualProject: unknown = workItem.fields?.['System.TeamProject'];

    if (typeof actualProject !== 'string' || !actualProject.trim()) {
      throw new BadRequestException(
        'Unable to validate the work item project.',
      );
    }

    if (actualProject.toLowerCase() !== configuredProject.toLowerCase()) {
      throw new BadRequestException(
        `Work item ${workItem.id} does not belong to the configured project.`,
      );
    }
  }
  async getSummary() {
    return this.azureDevOpsService.getWorkItemCounts();
  }
}
