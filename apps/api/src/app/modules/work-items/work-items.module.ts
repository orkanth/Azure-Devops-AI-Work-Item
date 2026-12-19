
import { Module } from '@nestjs/common';

import { WorkItemsController } from './work-items.controller';
import { GeneratedWorkItemsController } from './generated-work-items.controller';
import { WorkItemsService } from './work-items.service';

import { AzureDevOpsModule } from '../azure-devops/azure-devops.module';
import { AzureDevOpsMcpModule } from '../azure-devops-mcp/azure-devops-mcp.module';
import { AzureDevOpsMcpAdapterModule } from '../azure-devops-mcp-adapter/azure-devops-mcp-adapter.module';
import { ProviderGuard } from '../auth/guards/provider.guard';
import { JiraMcpModule } from '../jira-mcp/jira-mcp.module';
import { JiraGeneratedPublishingService } from './jira-generated-publishing.service';
@Module({
  imports: [
    AzureDevOpsModule,
    AzureDevOpsMcpModule,
    AzureDevOpsMcpAdapterModule,
    JiraMcpModule, 
  ],
  controllers: [
    WorkItemsController,
    GeneratedWorkItemsController,
  ],
  providers: [
    WorkItemsService,
    JiraGeneratedPublishingService,
    ProviderGuard,
  ],
})
export class WorkItemsModule {}
