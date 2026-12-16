
import {
  Body,
  Controller,
  Get,
  Post,
  UseGuards,
  BadRequestException,
} from '@nestjs/common';

import { ProviderGuard } from '../auth/guards/provider.guard';
import { RequireProvider } from '../auth/decorators/require-provider.decorator';
import { JiraMcpService } from '../jira-mcp/jira-mcp.service';

@Controller('jira')
@UseGuards(ProviderGuard)
@RequireProvider('jira')
export class JiraController {
  constructor(
    private readonly jiraMcpService: JiraMcpService,
  ) {}

  @Get('tools')
  async listTools() {
    return this.jiraMcpService.listTools();
  }

  @Post('tools/call')
  async callTool(
    @Body()
    body: {
      toolName: string;
      arguments?: Record<string, unknown>;
    },
  ) {
    const { toolName, arguments: args = {} } = body;

    if (
      typeof toolName !== 'string' ||
      !toolName.startsWith('jira_') ||
      typeof args !== 'object' ||
      args === null ||
      Array.isArray(args)
    ) {
      throw new BadRequestException('Invalid Jira MCP tool request');
    }

    const tools = await this.jiraMcpService.listTools();
    const isRegistered = tools.some(
      (tool) => tool.name === toolName,
    );

    if (!isRegistered) {
      throw new BadRequestException(
        `Jira MCP tool '${toolName}' is not registered`,
      );
    }

    return this.jiraMcpService.callTool(toolName, args);
  }

  @Get('health')
  async health() {
    return this.jiraMcpService.testConnection();
  }
}
