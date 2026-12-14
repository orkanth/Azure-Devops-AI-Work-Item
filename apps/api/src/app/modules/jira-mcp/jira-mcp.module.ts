
import { Module } from '@nestjs/common';
import { JiraMcpService } from './jira-mcp.service';

@Module({
  providers: [JiraMcpService],
  exports: [JiraMcpService],
})
export class JiraMcpModule {}
