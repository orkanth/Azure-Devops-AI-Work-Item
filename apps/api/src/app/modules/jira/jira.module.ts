import { Module } from '@nestjs/common';

import { JiraController } from './jira.controller';
import { JiraMcpModule } from '../jira-mcp/jira-mcp.module';

@Module({
  imports: [JiraMcpModule],
  controllers: [JiraController],
})
export class JiraModule {}