import { Module } from '@nestjs/common';

import { AzureDevOpsMcpModule } from '../azure-devops-mcp/azure-devops-mcp.module';
import { AzureDevOpsMcpAdapter } from './azure-devops-mcp-adapter.service';

@Module({
  imports: [AzureDevOpsMcpModule],
  providers: [AzureDevOpsMcpAdapter],
  exports: [AzureDevOpsMcpAdapter],
})
export class AzureDevOpsMcpAdapterModule {}