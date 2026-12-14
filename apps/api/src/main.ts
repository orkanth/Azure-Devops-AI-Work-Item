/**
 * This is not a production server yet!
 * This is only a minimal backend to get started.
 */

import 'dotenv/config';

import { Logger, ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { AppModule } from './app/app.module';
import { DocumentBuilder, SwaggerModule } from '@nestjs/swagger';
import { JiraMcpService } from './app/modules/jira-mcp/jira-mcp.service';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  const jiraMcpService = app.get(JiraMcpService);

  try {
    const result = await jiraMcpService.testConnection();

    console.log('========== JIRA MCP TEST ==========');
    console.log(JSON.stringify(result, null, 2));
    console.log('===================================');

    const project = await jiraMcpService.testProject('KAN');

    console.log('========== JIRA PROJECT TEST ==========');
    console.log(JSON.stringify(project, null, 2));
    console.log('=======================================');
  } catch (error) {
    console.error('Jira MCP connection failed:', error);
  }

  Logger.log(`Working directory: ${process.cwd()}`);
  Logger.log(`PORT loaded: ${JSON.stringify(process.env.PORT)}`);
 

  try {
    // Verify Jira connection
    const connection = await jiraMcpService.testConnection();

    console.log('JIRA CONNECTION:', connection);

    // Discover available Jira MCP tools
    const tools = await jiraMcpService.listTools();

    console.log('\n========== AVAILABLE JIRA MCP TOOLS ==========');

    console.log(
      tools.map((tool) => ({
        name: tool.name,
        description: tool.description,
      })),
    );

    console.log('Total Jira MCP Tools:', tools.length);
  } catch (error) {
    console.error('JIRA MCP TEST FAILED:', error);
  }
  app.enableCors({
    origin: ['http://localhost:4200', 'http://127.0.0.1:4200'],
    methods: ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'Authorization'],
  });

  const globalPrefix = 'api';
  app.setGlobalPrefix(globalPrefix);

  const port = Number(process.env.PORT) || 3000;
  const config = new DocumentBuilder()
    .setTitle('Azure DevOps API')
    .setDescription('API documentation')
    .setVersion('1.0')
    .build();

  const document = SwaggerModule.createDocument(app, config);
  SwaggerModule.setup('api', app, document);
  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      transform: true,
    }),
  );

  await app.listen(port);
  Logger.log(
    `Application is running on: http://localhost:${port}/${globalPrefix}`,
  );
}

bootstrap();
