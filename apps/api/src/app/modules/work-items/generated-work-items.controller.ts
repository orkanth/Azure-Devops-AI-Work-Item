import {
  Body,
  Controller,
  ForbiddenException,
  NotImplementedException,
  Post,
  Req,
  UseGuards,
} from '@nestjs/common';
import { Request } from 'express';

import { ProviderGuard } from '../auth/guards/provider.guard';
import { PublishGeneratedWorkItemsDto } from './dto/publish-generated-work-items.dto';
import { WorkItemsService } from './work-items.service';
import { JiraGeneratedPublishingService } from './jira-generated-publishing.service';

interface AuthenticatedRequest extends Request {
  user: {
    id: number;
    role: string;
    providers: string[];
  };
}

@Controller('work-items')
@UseGuards(ProviderGuard)
export class GeneratedWorkItemsController {
  constructor(
    private readonly workItemsService: WorkItemsService,
    private readonly jiraGeneratedPublishingService: JiraGeneratedPublishingService,
  ) {}

  @Post('publish-generated')
  async publishGenerated(
    @Body() dto: PublishGeneratedWorkItemsDto,
    @Req() request: AuthenticatedRequest,
  ) {
    const user = request.user;

    if (!user) {
      throw new ForbiddenException('Authenticated user not found.');
    }

    const isAdmin = user.role?.toLowerCase() === 'admin';

    if (!isAdmin && !user.providers?.includes(dto.provider)) {
      throw new ForbiddenException(
        `You do not have permission to access ${dto.provider}.`,
      );
    }

    // Do not send Jira requests to the Azure DevOps publisher.
    if (dto.provider === 'jira') {
      return this.jiraGeneratedPublishingService.publish(dto);
    }

    return this.workItemsService.publishGenerated(dto);
  }
}
