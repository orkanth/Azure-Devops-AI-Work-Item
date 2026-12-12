
import {
  Injectable,
  UnauthorizedException,
  InternalServerErrorException,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { JwtService } from '@nestjs/jwt';

@Injectable()
export class AuthService {
  constructor(
    private readonly jwtService: JwtService,
    private readonly configService: ConfigService,
  ) {}

  async login(email: string, password: string) {
    const adminEmail =
      this.configService.get<string>('ADMIN_EMAIL');

    const adminPassword =
      this.configService.get<string>('ADMIN_PASSWORD');

    if (!adminEmail || !adminPassword) {
      throw new InternalServerErrorException(
        'Admin credentials are not configured.',
      );
    }

    const emailMatches =
      email.trim().toLowerCase() === adminEmail.trim().toLowerCase();

    const passwordMatches = password === adminPassword;

    if (!emailMatches || !passwordMatches) {
      throw new UnauthorizedException(
        'Invalid email or password.',
      );
    }

    const user = {
      id: 1,
      email: adminEmail,
      name: 'Administrator',
      role: 'Admin',
    };

    const accessToken = await this.jwtService.signAsync({
      sub: user.id,
      email: user.email,
      role: user.role,
    });

    return {
      access_token: accessToken,
      user,
    };
  }
}
