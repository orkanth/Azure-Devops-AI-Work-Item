import {
  IsIn,
  IsOptional,
  IsString,
  MaxLength,
  MinLength,
} from 'class-validator';

export class UpdateWorkItemDto {
  @IsOptional()
  @IsString()
  @MinLength(1)
  @MaxLength(255)
  title?: string;

  @IsOptional()
  @IsString()
  @MaxLength(20000)
  description?: string;

  
  @IsOptional()
  @IsString()
  @MaxLength(20000)
  acceptanceCriteria?: string;
  
  @IsOptional()
  @IsString()
  @MinLength(1)
  @MaxLength(100)
  state?: string;

  @IsOptional()
  @IsIn(['Critical', 'High', 'Medium', 'Low'])
  priority?: 'Critical' | 'High' | 'Medium' | 'Low';

  @IsOptional()
  @IsString()
  @MaxLength(256)
  assignedTo?: string;
}