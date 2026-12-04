# Engineering Decisions — ClaimFlow

This document explains the technical decisions I have taken while developing ClaimFlow, why I have taken those decisions, the challenges I faced, and the trade-offs I considered during development.

## 001 — Application Architecture

**Decision:** I decided to use React with TypeScript for the frontend and FastAPI with Python for the backend. I am maintaining both the frontend and backend in a single repository.

**Why I chose this approach:** I wanted to keep the frontend and backend separate so that I could develop and maintain them independently. I chose TypeScript because it helps me identify type-related issues during development itself. I went with FastAPI because it makes API development straightforward, provides built-in request validation, and automatically generates API documentation.

Keeping everything in a single repository also makes it easier for me and anyone reviewing the project to understand the structure and set up the application locally.

**Trade-off:** The only additional effort with this approach is that I need to run two separate servers during local development. Considering the flexibility and maintainability it provides, I felt this was a reasonable trade-off.

## 002 — Local Development API Communication

**Decision:** I configured Vite's development proxy to forward all `/api` requests from the frontend to the FastAPI backend.

**Why I chose this approach:** I did not want to hardcode the backend URL in different parts of the frontend. By using the Vite proxy, I can make API calls using relative paths. It also helps me avoid unnecessary CORS configuration during local development.

**Trade-off:** I understand that the Vite proxy is only meant for development. When I deploy the application to production, I will need to configure API routing separately.

## 003 — Frontend API Service Layer

**Decision:** I created a separate API service module instead of writing API calls directly inside React components. I am using the native Fetch API for communication with the backend.

**Why I chose this approach:** As the application grows, there will be multiple components communicating with the backend. If I write API calls inside every component, it becomes difficult to maintain the code and handle errors consistently.

By keeping API communication in a separate module, I can reuse the same logic across different components and make changes in one place.

I also decided not to introduce additional libraries at this stage because the native Fetch API is sufficient for my current requirements.

**Trade-off:** If I need features like request timeouts, caching, or advanced request handling in the future, I will have to implement them separately or introduce a suitable library based on the requirement.

## 004 — Backend Connectivity and Failure Handling

**Decision:** I implemented a health check endpoint in the backend and added a connectivity status indicator with a manual retry option in the frontend.

**Why I chose this approach:** Before building the actual business features, I wanted to make sure that the frontend and backend were communicating properly. I also wanted to check how the frontend behaves when the backend is unavailable.

Instead of allowing the application to crash or leaving the user confused, I wanted the frontend to clearly show that the backend is not reachable and provide an option to retry.

**How I tested it:** I first ran both servers and verified that the frontend was able to communicate with the backend. Then I manually stopped the backend server and checked whether the frontend was showing the connectivity failure correctly.

After that, I restarted the backend and used the retry option. I was able to establish the connection again without refreshing the browser.

**Trade-off:** Currently, the application checks backend connectivity when the page loads or when the user clicks the retry button. I have not implemented continuous polling because I felt it was not necessary at this stage.

## 005 — Dependency Management

**Decision:** I am using a Python virtual environment, a pinned `requirements.txt` file for backend dependencies, and an npm lock file for frontend dependencies.

**Why I chose this approach:** I wanted to make sure that anyone cloning this repository could install the required dependencies and run the application without facing unnecessary version-related issues.

It also helps me maintain a consistent development environment across different machines.

**Issue I faced:** During the initial frontend setup, the npm installation failed because some files in my existing npm cache were owned by the root user.

Instead of using sudo, forcing the installation, or changing global system permissions, I created a separate npm cache that my user account could access. This resolved the issue, and I was able to continue the installation without changing any application dependencies.

## 006 — Repository Hygiene

**Decision:** I configured the `.gitignore` file to exclude unnecessary local and generated files from the repository.

These include Python virtual environments, installed npm dependencies, generated build files, local databases, environment secrets, logs, and local uploads.

**Why I chose this approach:** I wanted to keep the repository clean and include only the files that are actually required to understand, develop, and run the project.

There is no point in committing files that can be generated again by installing dependencies or running the application. I also wanted to make sure that sensitive information and unnecessary local data do not accidentally get committed to Git.

The repository will mainly contain the application source code, required configuration files, documentation, and relevant challenge datasets.

## 007 — Incremental Verification

**Decision:** I decided to develop the application step by step and verify each milestone before moving to the next one.

**Why I chose this approach:** Rather than building the entire application and testing everything at the end, I wanted to identify and fix issues as early as possible.

This makes debugging easier because I know what changes I have recently made and where a particular issue might be coming from.

**What I have verified so far:**

- All three automated backend tests passed.
- Frontend TypeScript compilation passed.
- Frontend production build completed successfully.
- ESLint validation passed without errors.
- Frontend and backend communication is working properly.
- Backend connectivity failure and recovery scenarios were manually tested successfully.

**What is still pending:** I have not yet implemented automated frontend tests, database integration tests, or business-rule validation. I will add these as I develop the respective features.

My approach is to make sure that the existing functionality is stable before introducing new features, rather than adding everything at once and dealing with multiple issues later.