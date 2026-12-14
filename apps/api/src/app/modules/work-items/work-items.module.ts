
import { Module } from '@nestjs/common';

import { WorkItemsController } from './work-items.controller';
import { WorkItemsService } from './work-items.service';
import { AzureDevOpsModule } from '../azure-devops/azure-devops.module';
import { AzureDevOpsMcpModule } from '../azure-devops-mcp/azure-devops-mcp.module';
import { AzureDevOpsMcpAdapterModule } from '../azure-devops-mcp-adapter/azure-devops-mcp-adapter.module';
import { ProviderGuard } from '../auth/guards/provider.guard';

@Module({
  imports: [
    AzureDevOpsModule,
    AzureDevOpsMcpModule,
    AzureDevOpsMcpAdapterModule,
  ],
  controllers: [WorkItemsController],
  providers: [WorkItemsService, ProviderGuard],
})
export class WorkItemsModule {}
