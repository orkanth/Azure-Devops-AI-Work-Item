import {
  ArrayMinSize,
  IsArray,
  IsIn,
  IsInt,
  IsOptional,
  IsString,
  IsUUID,
  MaxLength,
  MinLength,
  ValidateNested,
} from 'class-validator';

import { Type } from 'class-transformer';

export type GeneratedWorkItemType =
  | 'Epic'
  | 'Feature'
  | 'User Story'
  | 'Task'
  | 'Bug';

export class EvidenceReferenceDto {
  @IsUUID()
  document_id!: string;

  @IsString()
  @MinLength(1)
  @MaxLength(255)
  file_name!: string;

  @IsOptional()
  @IsInt()
  page_number!: number | null;

  @IsInt()
  chunk_index!: number;
}

export class GeneratedWorkItemDto {
  @IsIn(['Epic', 'Feature', 'User Story', 'Task', 'Bug'])
  type!: GeneratedWorkItemType;

  @IsString()
  @MinLength(3)
  @MaxLength(255)
  title!: string;

  @IsOptional()
  @IsString()
  @MaxLength(20000)
  description?: string;

  @IsOptional()
  @IsString()
  @MaxLength(255)
  assigned_to?: string;

  @IsOptional()
  @IsIn(['Critical', 'High', 'Medium', 'Low'])
  priority?: 'Critical' | 'High' | 'Medium' | 'Low';

  @IsOptional()
  @IsArray()
  @IsString({ each: true })
  acceptance_criteria?: string[];

  @IsOptional()
  @IsArray()
  @ValidateNested({ each: true })
  @Type(() => EvidenceReferenceDto)
  evidence?: EvidenceReferenceDto[];

  @IsOptional()
  @IsArray()
  @ValidateNested({ each: true })
  @Type(() => GeneratedWorkItemDto)
  children?: GeneratedWorkItemDto[];
}

export class PublishGeneratedWorkItemsDto {
  @IsIn(['azure-devops', 'jira'])
  provider!: 'azure-devops' | 'jira';

  @IsIn(['Epic', 'Feature', 'User Story', 'Task', 'Bug'])
  requested_type!: GeneratedWorkItemType;

  @IsArray()
  @ArrayMinSize(1)
  @ValidateNested({ each: true })
  @Type(() => GeneratedWorkItemDto)
  items!: GeneratedWorkItemDto[];

  @IsOptional()
  @IsString()
  @MaxLength(255)
  parent_reference?: string | null;

  @IsUUID()
  publishId!: string;
}
