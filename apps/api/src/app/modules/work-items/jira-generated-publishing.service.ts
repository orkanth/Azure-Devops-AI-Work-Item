import { BadRequestException, Injectable, Logger } from '@nestjs/common';
import { JiraMcpService } from '../jira-mcp/jira-mcp.service';
import {
  GeneratedWorkItemDto,
  PublishGeneratedWorkItemsDto,
} from './dto/publish-generated-work-items.dto';
interface JiraCreateIssueResult {
  success: boolean;
  id: string;
  key: string;
  url: string;
  parent_key: string | null;
}

export interface PublishedIssue {
  type: string;
  title: string;
  id: string;
  key: string;
  url: string;
  parent_key: string | null;
}
export interface JiraPublishingResult {
  success: boolean;
  status: 'completed' | 'partial';
  provider: 'jira';
  project_key: string;
  publishId: string;
  created: PublishedIssue[];
  reused: PublishedIssue[];
  errors: Array<{
    title: string;
    message: string;
  }>;
  summary: {
    created: number;
    reused: number;
    failed: number;
  };
}
@Injectable()
export class JiraGeneratedPublishingService {
  private readonly logger = new Logger(JiraGeneratedPublishingService.name);

  constructor(private readonly jiraMcpService: JiraMcpService) {}

  async publish(
    dto: PublishGeneratedWorkItemsDto,
  ): Promise<JiraPublishingResult> {
    const projectKey = dto.parent_reference?.trim();

    if (!projectKey) {
      throw new BadRequestException(
        'Jira project key is missing. Please select a Jira project before publishing.',
      );
    }

    const created: PublishedIssue[] = [];
    const errors: Array<{ title: string; message: string }> = [];

    for (const item of dto.items) {
      await this.publishItem(projectKey, item, null, created, errors);
    }

    const failed = errors.length;

    return {
      success: failed === 0,
      status: failed === 0 ? 'completed' : 'partial',
      provider: 'jira',
      project_key: projectKey,
      publishId: dto.publishId,
      created,
      reused: [],
      errors,
      summary: {
        created: created.length,
        reused: 0,
        failed,
      },
    };
  }

  private async publishItem(
    projectKey: string,
    item: GeneratedWorkItemDto,
    parentKey: string | null,
    created: PublishedIssue[],
    errors: Array<{ title: string; message: string }>,
  ): Promise<void> {
    const issueType = this.mapIssueType(item.type);

    try {
      const description = this.buildDescription(item);

      const result = await this.jiraMcpService.callTool<JiraCreateIssueResult>(
        'jira_create_issue',
        {
          project_key: projectKey,
          summary: item.title,
          issue_type: issueType,
          description,
          ...(parentKey ? { parent_key: parentKey } : {}),
        },
      );

      if (!result?.success || !result.key) {
        throw new Error(`Jira did not confirm creation of "${item.title}".`);
      }

      created.push({
        type: item.type,
        title: item.title,
        id: result.id,
        key: result.key,
        url: result.url,
        parent_key: result.parent_key ?? null,
      });

      this.logger.log(
        `Created Jira ${issueType}: ${result.key} - ${item.title}`,
      );

      for (const child of item.children ?? []) {
        await this.publishItem(projectKey, child, result.key, created, errors);
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);

      errors.push({
        title: item.title,
        message,
      });

      this.logger.error(`Failed to publish "${item.title}": ${message}`);
    }
  }

  private mapIssueType(type: string): string {
    const mapping: Record<string, string> = {
      Epic: 'Epic',
      Feature: 'Feature',
      'User Story': 'Story',
      Task: 'Task',
      Bug: 'Bug',
    };

    const issueType = mapping[type];

    if (!issueType) {
      throw new Error(`Unsupported Jira issue type: ${type}`);
    }

    return issueType;
  }

  private buildDescription(item: GeneratedWorkItemDto): string {
    const sections: string[] = [];

    if (item.description) {
      sections.push(item.description);
    }

    if (item.acceptance_criteria?.length) {
      sections.push(
        'Acceptance Criteria:\n' +
          item.acceptance_criteria
            .map((criterion, index) => `${index + 1}. ${criterion}`)
            .join('\n'),
      );
    }

    if (item.evidence?.length) {
      sections.push(
        'Document Evidence:\n' +
          item.evidence
            .map(
              (evidence) =>
                `- ${evidence.file_name}, Page ${evidence.page_number}, Chunk ${evidence.chunk_index}`,
            )
            .join('\n'),
      );
    }

    return sections.join('\n\n');
  }
}
