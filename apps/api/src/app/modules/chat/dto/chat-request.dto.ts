import {
  IsNotEmpty,
  IsOptional,
  IsString,
  MaxLength,
  IsIn,
} from 'class-validator';
export type WorkItemProvider = 'azure-devops' | 'jira';

export class ChatRequestDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(10000)
  question?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  conversation_id?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  project_id?: string;

  // Inside ChatRequestDto
  @IsOptional()
  @IsIn(['azure-devops', 'jira'])
  provider?: WorkItemProvider;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  project_key?: string;
}
