from django.core.management.base import BaseCommand, CommandError
from oauth2_provider.generators import generate_client_secret
from oauth2_provider.models import Application


class Command(BaseCommand):
    help = (
        'Create the OAuth client Meta Muse uses to connect to Luminexa. '
        'Prints the client secret once; store it in a password manager.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--name', default='Meta Muse', help='Label shown in the admin.')
        parser.add_argument(
            '--redirect-uri',
            action='append',
            required=True,
            dest='redirect_uris',
            help='Exact callback URL Muse gives you. Repeat for more than one.',
        )
        parser.add_argument(
            '--public',
            action='store_true',
            help='Create a public client (PKCE only, no client secret).',
        )

    def handle(self, *args, **options):
        redirect_uris = options['redirect_uris']
        for uri in redirect_uris:
            if not uri.startswith(('https://', 'http://localhost', 'http://127.0.0.1')):
                raise CommandError(f'Redirect URI must use https (or localhost for testing): {uri}')

        public = options['public']
        client_type = Application.CLIENT_PUBLIC if public else Application.CLIENT_CONFIDENTIAL
        # DOT hashes the secret on save, so keep the plain value here to print it once.
        plain_secret = '' if public else generate_client_secret()
        app = Application.objects.create(
            name=options['name'],
            client_type=client_type,
            authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
            redirect_uris=' '.join(redirect_uris),
            skip_authorization=True,
            client_secret=plain_secret,
        )

        self.stdout.write(self.style.SUCCESS(f'Created OAuth client "{app.name}".'))
        self.stdout.write(f'client_id: {app.client_id}')
        if not public:
            self.stdout.write(f'client_secret: {plain_secret}')
            self.stdout.write('Save the client secret now. It cannot be shown again.')
