
import { Module } from '@nestjs/common';
import { AzureDevOpsMcpService } from './azure-devops-mcp.service';

@Module({
  providers: [AzureDevOpsMcpService],
  exports: [AzureDevOpsMcpService],
})
export class AzureDevOpsMcpModule {}
