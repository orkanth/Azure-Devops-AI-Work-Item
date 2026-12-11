import {
  ArrayNotEmpty,
  ArrayUnique,
  IsArray,
  IsBoolean,
  IsInt,
  Equals,
  Min,
} from 'class-validator';

export class BulkDeleteWorkItemsDto {
  @IsArray()
  @ArrayNotEmpty()
  @ArrayUnique()
  @IsInt({ each: true })
  @Min(1, { each: true })
  workItemIds!: number[];

  @IsBoolean()
  @Equals(true)
  confirm!: boolean;
}