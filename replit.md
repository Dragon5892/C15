# Educational Smart Bot - البوت التعليمي الذكي

## Overview

This is an Arabic educational chatbot web application built with Flask that provides intelligent responses to students using Google's Gemini AI. The system features a hierarchical educational structure (grades → departments → subjects) with comprehensive content management, file uploads for educational materials, and a complete admin panel for system administration.

The application serves as an educational assistant that first searches a local database for answers and falls back to Gemini AI for generating new responses. It includes user management, conversation tracking, and detailed usage analytics.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Frontend Architecture
- **Technology**: Bootstrap 5 with custom CSS, vanilla JavaScript
- **UI Components**: Responsive design with Arabic RTL support using Google Fonts (Noto Sans Arabic)
- **Client-Side Features**: Real-time chat interface, file upload handling, admin dashboard with statistics
- **State Management**: Session-based state management with local storage for user preferences

### Backend Architecture
- **Framework**: Flask web application with CORS enabled for cross-origin requests
- **API Design**: RESTful API structure with unified handler supporting both `/api/<action>` and `/api?action=<action>` patterns
- **Session Management**: Secure session handling with configurable security settings for production
- **File Handling**: Secure file uploads with size limits (16MB max) and filename sanitization

### Database Architecture
- **Technology**: SQLite3 for lightweight, file-based storage
- **Schema Structure**: 
  - Hierarchical educational data (grades → departments → subjects)
  - User conversations with timestamps and session tracking
  - Educational content storage with file associations
  - Admin authentication and session management
- **Data Relationships**: Normalized structure with foreign key relationships between educational entities

### Authentication & Authorization
- **Admin Authentication**: Password-hash based authentication with secure session management
- **Session Security**: HTTP-only cookies with SameSite protection and secure flag for production
- **Environment-based Security**: Different security configurations for development vs production environments

### AI Integration Architecture
- **Primary AI Service**: Google Gemini AI integration for intelligent response generation
- **Fallback Strategy**: Local database search first, then AI generation for new content
- **Content Validation**: User approval workflow for non-curricular content before saving to database

## External Dependencies

### Third-Party Services
- **Google Gemini AI**: Primary AI service for generating educational responses and content
- **API Integration**: RESTful communication with Gemini API using requests library

### Frontend Libraries
- **Bootstrap 5.3.0**: UI framework for responsive design and components
- **Font Awesome 6.4.0**: Icon library for UI elements
- **Google Fonts**: Noto Sans Arabic font for proper Arabic text rendering

### Python Dependencies
- **Flask 2.3.3**: Core web framework
- **Flask-CORS 4.0.0**: Cross-origin resource sharing support
- **google-generativeai 0.3.2**: Official Google Gemini AI client library
- **Werkzeug 2.3.7**: WSGI utilities for secure file handling and password hashing
- **gunicorn 21.2.0**: Production WSGI server for deployment

### Environment Configuration
- **Required Environment Variables**:
  - `GEMINI_API_KEY`: Google Gemini AI API authentication
  - `FLASK_SECRET_KEY`: Flask session security key
  - `ADMIN_PASSWORD`: Admin panel access credentials
  - `FLASK_ENV`: Environment configuration (development/production)

### Storage & Deployment
- **File Storage**: Local filesystem for uploaded educational materials
- **Database Storage**: SQLite file-based database with automatic directory creation
- **Deployment Platform**: Optimized for Replit hosting with dynamic origin handling