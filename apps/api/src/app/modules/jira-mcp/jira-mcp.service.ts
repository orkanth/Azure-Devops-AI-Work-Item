import { Injectable, Logger, OnModuleDestroy } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';

@Injectable()
export class JiraMcpService implements OnModuleDestroy {
  private readonly logger = new Logger(JiraMcpService.name);

  private client?: Client;
  private connectionPromise?: Promise<Client>;

  constructor(private readonly configService: ConfigService) {}

  private async getClient(): Promise<Client> {
    if (this.client) {
      return this.client;
    }

    if (!this.connectionPromise) {
      this.connectionPromise = this.connect();
    }

    try {
      return await this.connectionPromise;
    } finally {
      this.connectionPromise = undefined;
    }
  }

  private async connect(): Promise<Client> {
    const url = this.configService.getOrThrow<string>('JIRA_MCP_URL');

    const client = new Client({
      name: 'workbridge-ai-nestjs',
      version: '1.0.0',
    });

    const transport = new StreamableHTTPClientTransport(new URL(url));

    try {
      await client.connect(transport);
      this.client = client;

      this.logger.log(`Connected to Jira MCP: ${url}`);

      return client;
    } catch (error) {
      await transport.close().catch(() => undefined);

      this.logger.error(
        'Failed to connect to Jira MCP',
        error instanceof Error ? error.stack : String(error),
      );

      throw error;
    }
  }

  async callTool<T = unknown>(
    toolName: string,
    args: Record<string, unknown> = {},
  ): Promise<T> {
    const client = await this.getClient();

    const result = await client.callTool({
      name: toolName,
      arguments: args,
    });

    const content = result.content;

    const textContent = Array.isArray(content)
      ? content
          .filter(
            (item): item is { type: 'text'; text: string } =>
              typeof item === 'object' &&
              item !== null &&
              'type' in item &&
              item.type === 'text' &&
              'text' in item &&
              typeof item.text === 'string',
          )
          .map((item) => item.text)
          .join('\n')
      : '';

    if (result.isError) {
      throw new Error(textContent || `MCP tool '${toolName}' failed`);
    }

    if (result.structuredContent !== undefined) {
      return result.structuredContent as T;
    }

    if (textContent) {
      try {
        return JSON.parse(textContent) as T;
      } catch {
        return textContent as T;
      }
    }

    return result.content as T;
  }

  async testConnection() {
    return this.callTool('jira_get_current_user', {});
  }

  async onModuleDestroy(): Promise<void> {
    if (this.client) {
      await this.client.close();
      this.client = undefined;
    }
  }
  async testProject(projectKey: string) {
    return this.callTool('jira_get_project', {
      project_key: projectKey,
    });
  }

  async listTools() {
    const client = await this.getClient();
    const result = await client.listTools();

    return result.tools.map((tool) => ({
      name: tool.name,
      description: tool.description,
      inputSchema: tool.inputSchema,
    }));
  }
}
