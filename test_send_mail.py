import smtplib
import ssl
import unittest
from email.message import EmailMessage
from unittest.mock import call, patch

from send_mail import smtp_send


class SmtpSendTest(unittest.TestCase):
    def setUp(self):
        self.smtp = self.enterContext(patch('send_mail.smtplib.SMTP'))
        self.smtp_ssl = self.enterContext(patch('send_mail.smtplib.SMTP_SSL'))
        self.msg = EmailMessage()

    def assert_verified(self, context):
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_implicit_tls(self):
        recipients = ['reader@example.org']
        smtp_send('smtp.example.org', 465, 'user', 'pwd', self.msg, recipients)

        self.smtp.assert_not_called()
        self.smtp_ssl.assert_called_once()
        self.assert_verified(self.smtp_ssl.call_args.kwargs['context'])
        self.assertEqual(self.smtp_ssl.return_value.method_calls, [
            call.login('user', 'pwd'),
            call.send_message(self.msg, from_addr='user', to_addrs=recipients),
            call.quit(),
        ])

    def test_starttls_before_login(self):
        smtp_send('smtp.example.org', 587, 'user', 'pwd', self.msg)

        self.smtp_ssl.assert_not_called()
        self.smtp.assert_called_once()
        client = self.smtp.return_value
        context = client.starttls.call_args.kwargs['context']
        self.assert_verified(context)
        self.assertEqual(client.method_calls, [
            call.ehlo(), call.starttls(context=context), call.ehlo(),
            call.login('user', 'pwd'), call.send_message(self.msg), call.quit(),
        ])

    def test_starttls_failure_prevents_login_and_delivery(self):
        client = self.smtp.return_value
        for error in (smtplib.SMTPNotSupportedError('no STARTTLS'),
                      ssl.SSLCertVerificationError('invalid certificate')):
            with self.subTest(error=error):
                client.reset_mock()
                client.starttls.side_effect = error
                client.quit.side_effect = smtplib.SMTPServerDisconnected()
                with self.assertRaises(type(error)) as raised:
                    smtp_send('smtp.example.org', 587, 'user', 'pwd', self.msg)
                self.assertIs(raised.exception, error)
                client.login.assert_not_called()
                client.send_message.assert_not_called()
                client.close.assert_called_once_with()
                self.smtp_ssl.assert_not_called()


if __name__ == '__main__':
    unittest.main()
