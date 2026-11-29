from fastapi import APIRouter

from job_apply_pro.api.routes import (
    ai,
    application_authority,
    board_application,
    browser,
    challenges,
    communications,
    core,
    dashboard,
    employer_handoff,
    final_submission,
    health,
    job_discovery,
    job_readiness,
    knowledge,
    operations,
    portals,
    provider_setup,
    recurring_configuration,
    recurring_preparation,
    recurring_search,
    runtime,
    scheduled_applications,
    scheduled_steps,
    search_execution,
    search_policy,
    workbench,
    workflows,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(dashboard.router)
api_router.include_router(workflows.router)
api_router.include_router(core.router)
api_router.include_router(job_discovery.router)
api_router.include_router(job_readiness.router)
api_router.include_router(runtime.router)
api_router.include_router(workbench.router)
api_router.include_router(browser.router)
api_router.include_router(provider_setup.router)
api_router.include_router(knowledge.router)
api_router.include_router(ai.router)
api_router.include_router(portals.router)
api_router.include_router(challenges.router)
api_router.include_router(communications.router)
api_router.include_router(operations.router)

api_router.include_router(recurring_configuration.router)
api_router.include_router(recurring_search.router)
api_router.include_router(recurring_preparation.router)

api_router.include_router(scheduled_steps.router)
api_router.include_router(scheduled_applications.router)

api_router.include_router(employer_handoff.router)

api_router.include_router(search_policy.router)

api_router.include_router(application_authority.router)

api_router.include_router(search_execution.router)

api_router.include_router(board_application.router)

api_router.include_router(final_submission.router)
