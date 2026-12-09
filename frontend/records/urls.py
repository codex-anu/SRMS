from django.urls import path
from . import views

app_name = 'records'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('assistant/', views.ai_assistant, name='ai_assistant'),
    path('gpa-calculator/', views.gpa_calculator, name='gpa_calculator'),
    path('semesters/', views.semester_results, name='semester_results'),
    path('academic/setup/', views.academic_setup, name='academic_setup'),
    path('academic/results/', views.term_results, name='term_results'),
    path('', views.dashboard, name='dashboard'),
    path('students/', views.list_students, name='list_students'),
    path('add/', views.add_student, name='add_student'),
    path('search/', views.search_student, name='search_student'),
    path('student/<str:student_id>/', views.student_details, name='student_details'),
    path('update/<str:student_id>/', views.update_student, name='update_student'),
    path('delete/<str:student_id>/', views.delete_student, name='delete_student'),
    path('results/', views.result_summary, name='result_summary'),
    path('export/', views.export_results, name='export_results'),
    path('export/csv/', views.export_results_csv, name='export_results_csv'),
    path('export/semesters/csv/', views.export_term_results_csv, name='export_term_results_csv'),
]
