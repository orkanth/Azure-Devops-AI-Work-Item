
import {
  Body,
  Controller,
  Headers,
  Post,
  Req,
  UseGuards
} from '@nestjs/common';
import { Request } from 'express';

import { ChatRequestDto } from './dto/chat-request.dto';
import { ChatResponse, ChatService } from './chat.service';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
interface AuthenticatedRequest extends Request {
  user: {
    id: number;
    email: string;
    name: string;
    role: string;
    providers: string[];
  };
}

@UseGuards(JwtAuthGuard)
@Controller('chat')
export class ChatController {
  constructor(private readonly chatService: ChatService) {}

  @Post()
  sendMessage(
    @Body() dto: ChatRequestDto,
    @Headers('authorization') authorization: string,
    @Req() request: AuthenticatedRequest,
  ): Promise<ChatResponse> {
    return this.chatService.sendMessage(
      dto,
      authorization,
      request.user,
    );
  }
}
