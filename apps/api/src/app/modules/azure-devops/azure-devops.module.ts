import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import { AzureDevOpsService } from './azure-devops.service';
import { AzureDevOpsMcpAdapterModule } from '../azure-devops-mcp-adapter/azure-devops-mcp-adapter.module';

@Module({
  imports: [ConfigModule, AzureDevOpsMcpAdapterModule],
  providers: [AzureDevOpsService],
  exports: [AzureDevOpsService],
})
export class AzureDevOpsModule {}